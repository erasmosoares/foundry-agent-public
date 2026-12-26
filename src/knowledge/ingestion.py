"""Create or update the Foundry vector store from staged knowledge files.

Usage:
    python -m src.knowledge.ingestion

The GitHub ingestion workflow stages Azure Blob source files in
``knowledge/data/`` before running this module. The durable manifest is stored
in Azure Blob; ``knowledge/vector-store.json`` is its local workflow copy.

Behavior (manifest: knowledge/vector-store.json):
  - Reuse the store when the manifest contains a vector_store_id.
  - Read supported files from knowledge/data/ recursively.
  - Upload each unique file content only once.
  - Upload only new or changed content (SHA-256 hashes).
  - Detach replaced or locally removed files from the vector store.
  - Save file IDs and hashes in the manifest for later runs.
  - The real manifest is gitignored; only the example is committed.

Requirements: PROJECT_ENDPOINT in .env and `az login` (DefaultAzureCredential).
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from openai import NotFoundError

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "knowledge" / "data"
MANIFEST_PATH = REPO_ROOT / "knowledge" / "vector-store.json"
STORE_NAME = "foundry-agent-kb"

SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt", ".docx", ".html"}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        return {"vector_store_id": None, "name": STORE_NAME, "files": {}}
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_manifest(manifest: dict) -> None:
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=MANIFEST_PATH.parent,
            prefix=f".{MANIFEST_PATH.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            json.dump(manifest, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, MANIFEST_PATH)
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()
    print(f"Manifest saved to {MANIFEST_PATH}")


def wait_for_store_ready(openai_client, store_id: str, timeout_s: int = 600) -> None:
    """Wait until the vector store reaches the completed status."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        store = openai_client.vector_stores.retrieve(vector_store_id=store_id)
        status_value = getattr(store.status, "value", store.status)
        status = str(status_value).lower()
        if status == "completed":
            print(f"Vector store {store_id} is ready.")
            return
        if status in {"failed", "cancelled", "expired"}:
            raise RuntimeError(f"Vector store {store_id} ended with status '{status}'.")
        print(f"Vector store is indexing... (status: {status})")
        time.sleep(10)
    raise TimeoutError(f"Vector store {store_id} did not become ready within {timeout_s}s.")


def manifest_file_hash(record: object) -> str | None:
    """Read a file hash from either the legacy or current manifest format."""
    if isinstance(record, dict):
        return record.get("sha256")
    return record if isinstance(record, str) else None


def manifest_file_id(record: object) -> str | None:
    """Read the uploaded file ID from the current manifest format."""
    if isinstance(record, dict):
        file_id = record.get("file_id")
        return file_id if isinstance(file_id, str) else None
    return None


def list_vector_store_file_ids_by_name(openai_client, store_id: str) -> dict[str, list[str]]:
    """Index attached files by filename to migrate older manifests safely."""
    file_ids_by_name: dict[str, list[str]] = defaultdict(list)
    vector_files = openai_client.vector_stores.files.list(
        vector_store_id=store_id
    )
    for vector_file in vector_files:
        file_info = openai_client.files.retrieve(file_id=vector_file.id)
        file_ids_by_name[file_info.filename].append(vector_file.id)
    return dict(file_ids_by_name)


def detach_vector_store_file(
    openai_client, store_id: str, file_id: str
) -> None:
    """Remove a file from this vector store without deleting the uploaded file."""
    openai_client.vector_stores.files.delete(
        vector_store_id=store_id,
        file_id=file_id,
    )


def discover_source_files() -> dict[str, Path]:
    """Find supported files recursively under knowledge/data."""
    files: dict[str, Path] = {}
    for path in DATA_DIR.rglob("*"):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            relative_path = path.relative_to(DATA_DIR).as_posix()
            files[relative_path] = path
    return dict(sorted(files.items()))


def main() -> None:
    load_dotenv(REPO_ROOT / ".env")
    project_endpoint = os.environ.get("PROJECT_ENDPOINT")
    if not project_endpoint:
        raise SystemExit("PROJECT_ENDPOINT is not set; copy .env.example to .env.")

    manifest = load_manifest()
    manifest_files = manifest.get("files", {})
    if not isinstance(manifest_files, dict):
        manifest_files = {}

    configured_store_id = os.environ.get("FILE_SEARCH_VECTOR_STORE_ID", "").strip()
    manifest_store_id = manifest.get("vector_store_id")
    if configured_store_id and manifest_store_id and configured_store_id != manifest_store_id:
        raise SystemExit(
            "FILE_SEARCH_VECTOR_STORE_ID does not match the vector_store_id in "
            "knowledge/vector-store.json. Update one so ingestion and the agent "
            "use the same vector store."
        )
    manifest_store_id = configured_store_id or manifest_store_id
    if manifest_store_id:
        manifest["vector_store_id"] = manifest_store_id

    current_files = discover_source_files()
    if not current_files and not manifest.get("vector_store_id"):
        print("Nothing to index: add files to knowledge/data/")
        print(f"Supported extensions: {sorted(SUPPORTED_EXTENSIONS)}")
        return

    current_hashes = {
        name: sha256_of(path) for name, path in current_files.items()
    }
    credential = DefaultAzureCredential()
    project_client = AIProjectClient(
        endpoint=project_endpoint, credential=credential
    )
    try:
        with project_client, project_client.get_openai_client() as openai_client:
            store_id = configured_store_id or manifest_store_id
            if store_id:
                try:
                    store = openai_client.vector_stores.retrieve(
                        vector_store_id=store_id
                    )
                    print(f"Reusing existing vector store: {store.id}")
                except NotFoundError:
                    print(f"Vector store {store_id} was not found; creating a new one.")
                    store_id = None
                    manifest_files = {}
                    manifest.pop("pending_uploads", None)

            if not store_id:
                if not current_files:
                    manifest["vector_store_id"] = None
                    manifest["files"] = {}
                    manifest["name"] = STORE_NAME
                    manifest.pop("pending_uploads", None)
                    save_manifest(manifest)
                    print("No local files to upload; cleared the stale manifest.")
                    return
                store = openai_client.vector_stores.create(name=STORE_NAME)
                store_id = store.id
                print(f"Vector store created: {store_id}")
                manifest_files = {}

            remote_ids_by_name: dict[str, list[str]] = {}
            if (not manifest_files and bool(current_files)) or any(
                not manifest_file_id(record)
                for record in manifest_files.values()
            ):
                remote_ids_by_name = list_vector_store_file_ids_by_name(
                    openai_client, store_id
                )

            previous_ids_by_hash: dict[str, list[str]] = defaultdict(list)
            previous_file_ids: set[str] = set()
            for name, record in manifest_files.items():
                file_name = Path(name).name
                known_hash = manifest_file_hash(record)
                file_id = manifest_file_id(record)
                if not file_id:
                    matching_ids = remote_ids_by_name.get(file_name, [])
                    if len(matching_ids) == 1:
                        file_id = matching_ids[0]
                    elif len(matching_ids) > 1:
                        print(
                            f"Cannot safely match legacy file '{name}' to one "
                            "vector-store file because filenames are duplicated."
                        )
                if known_hash and file_id:
                    previous_ids_by_hash[known_hash].append(file_id)
                    previous_file_ids.add(file_id)

            # When adopting a pre-existing store with only its ID configured,
            # safely recognize existing files by unique filename to avoid
            # uploading duplicates during the first Blob-backed sync.
            if not manifest_files and current_files:
                local_names: dict[str, list[str]] = defaultdict(list)
                for name in current_files:
                    local_names[Path(name).name].append(name)
                for filename, names in local_names.items():
                    matching_ids = remote_ids_by_name.get(filename, [])
                    if len(names) == 1 and len(matching_ids) == 1:
                        name = names[0]
                        digest = current_hashes[name]
                        file_id = matching_ids[0]
                        previous_ids_by_hash[digest].append(file_id)
                        previous_file_ids.add(file_id)
                    elif matching_ids:
                        print(
                            f"Cannot safely adopt existing '{filename}': "
                            "the filename is duplicated locally or remotely."
                        )

            pending_uploads = manifest.get("pending_uploads", {})
            if isinstance(pending_uploads, dict):
                for digest, file_id in pending_uploads.items():
                    if isinstance(digest, str) and isinstance(file_id, str):
                        previous_ids_by_hash[digest].append(file_id)
                        previous_file_ids.add(file_id)
            else:
                pending_uploads = {}

            # Hash identical files from either folder to one vector-store file.
            current_names_by_hash: dict[str, list[str]] = defaultdict(list)
            for name, digest in current_hashes.items():
                current_names_by_hash[digest].append(name)

            retained_id_by_hash: dict[str, str] = {}
            files_to_upload: dict[str, tuple[str, Path]] = {}
            for digest, names in current_names_by_hash.items():
                previous_ids = previous_ids_by_hash.get(digest, [])
                if previous_ids:
                    retained_id_by_hash[digest] = previous_ids[0]
                else:
                    name = names[0]
                    files_to_upload[digest] = (name, current_files[name])

            if not files_to_upload and len(previous_file_ids) == len(
                set(retained_id_by_hash.values())
            ):
                wait_for_store_ready(openai_client, store_id)
                print(f"Nothing changed; reusing vector store {store_id}.")
                next_files = {
                    name: {
                        "sha256": digest,
                        "file_id": retained_id_by_hash[digest],
                    }
                    for name, digest in current_hashes.items()
                }
                changed = (
                    manifest_files != next_files
                    or bool(manifest.get("pending_uploads"))
                )
                if changed:
                    manifest["files"] = next_files
                    manifest.pop("pending_uploads", None)
                    save_manifest(manifest)
                return

            print(f"Uploading {len(files_to_upload)} new or changed unique file(s)...")
            for digest, (name, path) in files_to_upload.items():
                with path.open("rb") as file_handle:
                    uploaded = openai_client.vector_stores.files.upload_and_poll(
                        vector_store_id=store_id,
                        file=file_handle,
                    )
                retained_id_by_hash[digest] = uploaded.id
                pending_uploads[digest] = uploaded.id
                manifest["vector_store_id"] = store_id
                manifest["pending_uploads"] = pending_uploads
                save_manifest(manifest)
                print(f"  {name} -> {uploaded.id}")

            next_files = {
                name: {
                    "sha256": digest,
                    "file_id": retained_id_by_hash[digest],
                }
                for name, digest in current_hashes.items()
            }
            retained_file_ids = set(retained_id_by_hash.values())
            stale_file_ids = previous_file_ids - retained_file_ids
            for file_id in sorted(stale_file_ids):
                detach_vector_store_file(openai_client, store_id, file_id)
                print(f"  Removed stale vector-store file {file_id}")

            wait_for_store_ready(openai_client, store_id)
            manifest["vector_store_id"] = store_id
            manifest["name"] = STORE_NAME
            manifest["files"] = next_files
            manifest.pop("pending_uploads", None)
            save_manifest(manifest)
            print("Knowledge base is ready.")
    finally:
        credential.close()


if __name__ == "__main__":
    main()

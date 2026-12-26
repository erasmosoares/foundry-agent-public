# Costs and quotas

[Walkthrough](../README.md) · [Quota errors](troubleshooting.md#insufficientquota) · [Cleanup](../README.md#destroy-an-environment-or-the-entire-setup)

## Deployment capacity

[Terraform](../infra/terraform/models.tf) requests the following SKU capacity
units. Check each model and deployment type separately in the target region.
Use [Azure quota management](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/quota)
to check current availability.

| Model | SKU | Dev | Prod |
|---|---|---:|---:|
| `gpt-4.1-mini` | GlobalStandard | 50 | 50 |
| `text-embedding-3-small` | Standard | 20 | 80 |

## Shared quota example

For the embedding deployment in this project, each capacity unit represents
1,000 tokens per minute. Suppose the pool has 350 units and other deployments
already use 240.

| Stage | Used | Available |
|---|---:|---:|
| Before this project | 240 | 110 |
| After dev adds 20 | 260 | 90 |
| After prod adds 80 | 340 | 10 |

If dev already uses 100 units, the reported usage of 340 includes dev.
Reducing it to 20 releases 80 units. Confirm 90 are available before promoting.
These numbers illustrate one deployment and do not report live quota.

## Estimate running costs

### Monthly simulations

For a 30-day month across dev and prod combined, the estimated subtotal ranges
from **$2.18 to $275.00 USD**. Each turn includes one question and its answer.
Count smoke evaluation turns alongside user traffic.

| Usage | Turns/day | Turns/month | Indexed GB | Blob GB | Model tokens | File Search storage | Blob storage | Monthly subtotal |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Low | 30 | 900 | 0.5 | 1 | $2.16 | $0.00 | $0.02 | **$2.18** |
| Medium | 300 | 9,000 | 5 | 10 | $21.60 | $12.00 | $0.20 | **$33.80** |
| High | 3,000 | 90,000 | 20 | 100 | $216.00 | $57.00 | $2.00 | **$275.00** |

**Assumptions** for the default Canada East deployment, using USD retail
rates checked on December 25, 2026 in the [Azure Retail Prices API](https://prices.azure.com/api/retail/prices).

- **GPT-4.1 mini Global Standard** averages 4,000 uncached input tokens
  (including instructions, history and retrieved passages) and 500 output tokens
  across all model calls per turn. At $0.40 per million input tokens and $1.60
  per million output tokens, each additional 1,000 turns costs **$2.40**.
- **File Search** uses the global storage rate of $0.10 per GB per day.
  The simulation applies the [1 GB free allowance](https://azure.microsoft.com/en-us/pricing/details/foundry-agent-service/)
  once across both environments. Use average daily indexed size, which can differ
  from the size of the original files. Check which storage meter your account uses.
- **Hot LRS Blob Storage** costs $0.02 per GB per month in this example.
  Include source files, manifests and Terraform state across all accounts.

For **medium usage**, 9,000 turns consume 36 million input tokens ($14.40)
and 4.5 million output tokens ($7.20). Four billable indexed GB add $12.00
and 10 GB of Blob storage adds $0.20, totaling **$33.80**.

These subtotals exclude separately billed tool or embedding calls, storage
transactions, network transfer, GitHub Actions minutes and taxes. Add those
from your usage reports. The embedding quota allocation alone does not tell
you how many tokens were processed.

### Adapt the estimate to your workload

Capacity limits throughput. To estimate spend, record expected usage separately
for dev and prod and apply current rates for the selected region and agreement.

| Source | What to measure |
|---|---|
| Chat and evaluations | Input and output tokens per turn, turns per day, and online smoke runs |
| File Search | Indexed storage over time and tool calls at the applicable service rates |
| Blob Storage | Source, manifest and state storage, transactions and applicable transfer charges |
| GitHub Actions | Runner minutes for CI, deployment and scheduled or manual ingestion |

Check [Azure OpenAI pricing](https://azure.microsoft.com/en-us/pricing/details/azure-openai/)
and [Blob Storage pricing](https://azure.microsoft.com/en-us/pricing/details/storage/blobs/).
Start with a small test corpus and compare actual usage after one ingestion
and evaluation cycle. Include the daily dev workflow in the estimate.

When the project ends, follow the [cleanup sequence](../README.md#destroy-an-environment-or-the-entire-setup).
Verify the remaining resources in Azure before removing the shared backend.

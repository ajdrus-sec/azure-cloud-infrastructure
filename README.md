# Azure Cloud Infrastructure

**A VM hits 98% CPU at 08:01 UTC. Why does the alert first fire at 08:09?**

This lab pairs a resource-group [Azure Resource Manager template](azuredeploy.json) with a [local CPU incident replay](replay.py). The replay reads the threshold from the template. The timestamps and readings are synthetic. The template has not been deployed or validated against a live Azure subscription.

## Run the investigation offline

Extract the repository and run these commands from its directory with Python 3.10 or later. Windows users can substitute `py` for `python`. No packages, credentials or Azure account are needed.

```sh
python replay.py
python replay.py --json > timeline.json
python -m unittest -v
```

| UTC | CPU | Five-minute mean | Decision |
| --- | ---: | ---: | --- |
| 08:01 | 98% | Incomplete | Wait for a complete window. The first five readings average 34%. |
| 08:08 | 93% | 77.8% | Below threshold. |
| 08:09 | 91% | 92.0% | Open one incident. |
| 08:11 | 30% | 78.2% | First healthy check. Keep the incident open. |
| 08:13 | 20% | 50.6% | Third consecutive healthy check. Resolve the alert. |

**Experiment:** Copy `azuredeploy.json` to `alternate.json`. Change the numeric threshold from 80 to 95 and run `python replay.py --template alternate.json`. No complete window crosses 95%. The isolated peak still reaches 98%.

The model uses one sample per minute and a strict greater-than comparison. Missing data clears the window and interrupts recovery. This is a lab convention. Real ingestion delays and missing metrics can change evaluation times.

## Infrastructure

```mermaid
flowchart LR
  NSG[Inbound deny rule] --> S[Private subnet]
  S --> NIC[Private NIC]
  NIC --> VM[Ubuntu VM]
  VM --> A[CPU metric alert]
```

The VNet uses 10.42.0.0/16. Its workload subnet uses 10.42.1.0/24 with default outbound access disabled. The VM has boot diagnostics, a standard managed OS disk and no public IP. Password authentication is disabled. A public key is required for provisioning. The network deliberately offers no interactive sign-in path. No notification action group is configured.

## Operator runbook

1. Confirm the affected resource ID and UTC evaluation window. Compare the average with the peak and check for gaps.
2. Check workload latency, scheduled jobs and recent changes. For a burstable size, review CPU credits if available. Record what remains unknown.
3. If users are affected, escalate to the workload owner with the timeline. Obtain approval before restarting or resizing.
4. Verify application recovery separately from alert recovery. Record the impact and follow-up owner.

> **Överlämning till nästa skift**  
> CPU-larmet för vm-ops utlöstes 08.09 UTC när femminutersmedelvärdet nådde 92 %. Larmet återställdes 08.13. Underlaget visar varken orsaken eller hur användarna påverkades. Kontrollera schemalagda jobb och svarstider för samma period innan ärendet stängs.

## Optional Azure preflight

Use an authorized sandbox with a dedicated, empty resource group. Verify the selected subscription, regional VM size availability, quota, image availability and expected costs first. The example uses Bash and Azure CLI. Replace the group name and public key path with your own lab values.

```bash
az account show --query '{subscription:name,id:id}'
GROUP='your-existing-empty-lab-group'
PUBLIC_KEY="$(cat ~/.ssh/id_rsa.pub)"
az deployment group validate --resource-group "$GROUP" --template-file azuredeploy.json --parameters sshPublicKey="$PUBLIC_KEY"
az deployment group what-if --resource-group "$GROUP" --template-file azuredeploy.json --parameters sshPublicKey="$PUBLIC_KEY"
```

Stop at preview. Review the five resources and investigate unexpected changes. Never supply a private key. A live deployment can incur charges. If you separately deploy, remove only the lab resources after testing and verify that no disks or alert rules remain.

[Tests](test_lab.py) check selected template properties and the replay logic. They do not replace Azure provider validation.

Microsoft Learn · [Metric alert schema](https://learn.microsoft.com/en-us/azure/templates/microsoft.insights/2018-03-01/metricalerts) · [VM metrics](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/supported-metrics/microsoft-compute-virtualmachines-metrics) · [Alert lifecycle](https://learn.microsoft.com/en-us/azure/monitoring-and-diagnostics/monitoring-overview-alerts)

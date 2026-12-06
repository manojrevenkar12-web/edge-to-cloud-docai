# 3. Data residency is a hard rule, not a cost

## Context
Staff files, complaints and some grant documents may not leave the institution. A cost- or latency-optimising
router would occasionally send them to the cloud, for example when the on-prem server is down.

## Decision
`allowed` data classes per target live in `configs/targets.yml` and the router never overrides them. When the
on-prem server is down, restricted documents go to the small model on the office edge box and then to a clerk.
The cloud side has no restricted inbox at all; the Event Grid handler refuses one if it ever appears.

## Consequences
The ablation that ignores residency is barely cheaper and sends restricted documents to the cloud on the outage
day. Restricted work has less capacity during an outage and some of it waits.

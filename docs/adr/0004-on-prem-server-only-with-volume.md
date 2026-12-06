# 4. Buy the on-prem GPU server only with the volume to fill it

## Context
On-prem LLM serving is the default answer for sensitive documents. Its cost is fixed whether it is used or not.

## Decision
The study prices the platform with and without the server and sweeps daily volume. At the simulated volume the
edge boxes plus the cloud handle escalations at the same accuracy, so the server is recommended only where the
sweep shows it pays, or where restricted volume would overload the edge boxes.

## Consequences
The recommendation depends on the price and throughput assumptions in `configs/targets.yml`; change them to a
client's real numbers and re-run the sweep before buying hardware.

# 1. Read every page on the edge first

## Context
Most pages in a public body's post room are clean: a digital PDF or a decent scan of a known form. Sending each to
a model costs money and time and moves data; sending each to a clerk costs more.

## Decision
A box in each office runs Tesseract, an int8 ONNX classifier and the rules on every page. A gate finishes the
document there when every field is present, no validator failed and the lines the values came from were read
confidently. The thresholds are set on a past quarter at half the target error rate.

## Consequences
About nine in ten documents finish without a model or a person. Removing the gate (every page to a model) costs
more and misses more deadlines. The gate's own error rate drifts when forms or scan quality change, so it is
re-set each quarter on fresh past documents, never on the quarter being scored.

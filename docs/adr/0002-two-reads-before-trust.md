# 2. A model's answer needs a second read

## Context
Language models extract fields well, but a wrong date or amount looks exactly like a right one. A model acting
alone sends several percent of documents out with a wrong field and nobody looks.

## Decision
A model's answer is accepted without a person only when each field matches the rules' independent read of the same
page, or a validator proves it (check digit and office prefix on the reference, the organisation register, net +
VAT = total on invoices). Otherwise a clerk checks the pre-filled fields.

## Consequences
Wrong documents fall well below what clerks achieve keying by hand. New forms, where the rules cannot read the date,
go to a clerk until the rules learn the new labels: slower, not silently wrong.

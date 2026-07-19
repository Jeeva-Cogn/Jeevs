# Threat model — expense-tracker

Scope: a local, single-user tool; no network surface, no credentials.

- Input handling: amounts and dates are validated (`ExpenseError` on bad
  input); category is normalized. CLI arguments parse through argparse.
- Data exposure: the JSON store is plaintext by design (local personal
  data); the store path is operator-chosen. Recommendation recorded: keep
  the store out of shared directories.
- Injection surface: none — no SQL, no shell interpolation, no HTML
  rendering of user input (the web page is a static entry form).
- Findings: none blocking.

Our monthly budget report is missing charges. A subscription first billed on 2027-01-31 shows no charge at all in February 2027, and the same thing happens in some other months. Subscriptions billed on other days of the month look fine.

When a billing day doesn't exist in a month, the charge should land on the last day of that month (for example 2027-02-28, or 2028-02-29 in a leap year). The following month it goes back to the original day (2027-03-31).

Find and fix the bug. Keep the public API the same.

The existing tests run with `python3 -m unittest`.

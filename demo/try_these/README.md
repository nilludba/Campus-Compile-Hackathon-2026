# Try these on the site

Upload all files of one folder at once on https://cbam-helfer.streamlit.app/tool?embed=true and compare with the last column.
Folders 01-10 are fictional invoices from the field test (`eval/`), each built around one trap; the right answer was written by hand.

| Folder | What it tests | CBAM goods 2026 | Right decision |
|---|---|---|---|
| `01_steel_only_from_EU` | 65 t steel, all of EU origin: not CBAM | 0.0 t | exempt |
| `02_chinese_steel_via_german_trader` | trader in Germany, goods made in China: CBAM | 57.0 t | authorisation needed |
| `03_order_crosses_50t` | invoices 41 t, with the open order 53 t | 41.0 t + order 12.0 t | authorisation needed |
| `04_just_over_50t` | 0.1 t over the limit | 50.1 t | authorisation needed |
| `05_gross_and_net_weight` | net 47.5 t counts, gross 50.4 t would not be exempt | 47.5 t | exempt |
| `06_us_invoice_in_lbs` | weights in pounds | 27.0 t | exempt |
| `07_erp_csv_export` | ERP export with semicolons, German headers, one scrap line | 30.0 t | exempt |
| `08_norway_switzerland_origin` | 58 t aluminium from Norway/Switzerland (Annex III): not CBAM | 0.0 t | exempt |
| `09_scrap_and_excluded_codes` | scrap, ferro-silicon, nails, baking trays: only 9 t count | 9.0 t | exempt |
| `10_same_file_twice` | upload the same file twice: counted once | 21.0 t | exempt |
| `11_real_invoices_other_sectors` | real invoices of other companies (furniture shop, Coolblue, Saeco, AWS) | 0 t | no CBAM goods; the site must not invent any. Without a text table it says so, or lets the AI read the file |

Folder 11: sample invoices from the open-source project invoice2data (MIT licence, https://github.com/invoice-x/invoice2data, `tests/compare`).
Real steel or aluminium invoices are confidential and not published, so the CBAM cases use generated invoices.

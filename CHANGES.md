# Software Correction Review

Source reviewed: `Software Correction Points - PPT (1).pptx`
Review date: 2026-10-05
Patch: `CMS_Linux_Patch_Software_Corrections_1.2.0.zip`

## Update 1.9.8 - Global Calibration Pvt. Ltd. header
- Updated the shared header banner to explicitly show `GLOBAL CALIBRATION Pvt. Ltd.` and the supplied company address/contact details.
- Kept the existing GC/NABL logo, signature, seal, QR positioning, report body, and data mapping unchanged.
- Verified the PDF header renders with the updated company identity.

## Update 1.9.7 - Uploaded template assets for Excel and PDF
- Replaced the older report asset set with the exact GC logo, NABL logo, calibrated signature, authorised signature, seal, and QR assets extracted from the uploaded instrument template.
- Uses the same assets in Excel and PDF generation while preserving existing report-body templates and data fields.
- Removed the fallback logo injection that could create a second GC logo in Excel output.

## Update 1.9.6 - Consistent report logo and image rendering
- Removed pre-existing header and footer image objects before placing the supplied GC/NABL logos, signatures, seal, and QR code.
- Prevented duplicate or incorrectly sized logos when an instrument template already contains its own header images.
- Preserved body watermarks and all existing report data/template content.

## Update 1.9.5 - Portrait report and reference image positions
- Used the supplied Digital Vernier Caliper template only for header/footer logo and image positions.
- Updated positions to GC logo `B1`, NABL logo `P1`, calibrated signature `E`, seal `G`, QR code `M`, and authorised signature `Q` in the detected footer row.
- Changed generated Excel and PDF reports to A4 portrait orientation.
- Kept the existing instrument-specific report template content and data mapping unchanged.

## Update 1.9.4 - Fixed certificate detail placement
- Fixed customer details writing into the adjacent SRC Date cell in templates with merged customer blocks.
- Fixed procedure text writing into neighboring discipline fields.
- Preserved customer, SRC date, receipt date, calibration date, certificate issue date, due date, condition, and procedure fields in their exact template sections.
- Added fit-to-cell formatting for long values to prevent overlaps without changing report tables or other workflows.

## Update 1.9.3 - Template-aware report frame placement
- Fixed duplicate header text caused by printing the supplied banner image together with a second cell-based copy.
- Detects each uploaded template's actual footer rows instead of assuming rows 44-46.
- Replaces older footer images in the detected footer frame so signatures, seal, QR code, and authority fields appear once.
- Keeps instrument-specific report tables and all non-report workflows unchanged.

## Update 1.9.2 - Exact reference report identity fields
- Updated the generated Excel and PDF certificate frame to use the supplied reference accreditation `CC-3640`.
- Updated the supplied footer authority and issue fields to `Nageshwar Sharma` and `04/07/23`.
- Kept all instrument data mapping, result tables, and application workflows unchanged.

## Update 1.9.1 - Reference certificate header and footer
- Applied the supplied Global Calibration header frame to generated Excel certificates, including the company banner, GC logo, NABL logo, accreditation reference, address, phone, email, and website.
- Applied the supplied certificate footer assets and fields, including calibrated-by and authorised-by areas, signatures, GC seal, QR code, end-of-certificate text, format number, issue number, and issue date.
- Updated the fallback PDF certificate header to use the same supplied company banner and NABL/GC branding.
- Kept certificate data mapping, instrument-specific layouts, and all other application workflows unchanged.

## Update 1.8.4 - Reference certificate report mapping
- Added the supplied Digital Vernier Caliper certificate workbook as the instrument-specific report template.
- Corrected merged-cell metadata mapping for certificate, SRC, job, ULR, dates, instrument details, environment, and procedure values.
- Master traceability rows and calibration readings now populate their detected workbook columns without shifting certificate headers.
- Built-in PDF fallback now keeps only the logo in the report header.

## Update 1.8.3 - Search removal and list pagination
- Removed the global Search current page bar from the application header.
- SRC Inward and Pending Calibration now show 15 records per page with direct page navigation.
- SRC filter values remain applied while moving between pages.
- Existing filters, sorting, routes, and record workflows remain unchanged.

## Update 1.8.2 - Settings scope reduced
- Settings now displays only Non-NABL prefix/number maintenance and Unit Dropdown Values.
- Other Settings sections are removed from the Settings page without changing their stored values or existing handlers.
- Saving the retained Settings fields updates only Non-NABL and unit values, preserving all other configuration.

## Update 1.8.1 - Master Trace printable record
- Added a per-record Print Master Trace action beside the existing Master Trace actions.
- The printable A4 PDF includes master instruments, asset codes, dispatch, receipt, engineer, receiver, condition, status, remarks, and barcode details.
- Existing register PDF, Excel export, barcode, and workflow behavior remain unchanged.

## Update 1.8.0 - Typeable Master Trace instruments
- Master Trace now supports selecting a Master Sheet instrument from a dropdown-style datalist or typing an unavailable instrument name.
- Each master row has its own Asset Code field.
- Asset Code auto-fills when a selected Master Sheet instrument provides one and remains editable for unavailable instruments.
- Existing multiple-master storage and all other workflows remain unchanged.

## Update 1.7.0 - Delivery Challan edit and adaptive PDF table
- Added Edit actions to the Delivery Challan register and detail page.
- Existing challan header and item details can be updated without changing the data model.
- PDF table rows now expand according to the longest entered cell and wrap particulars, quantity, and remarks inside their columns.
- Existing PDF header, challan numbering, and other workflows remain unchanged.

## Update 1.6.0 - Report instrument data and A4 header
- Corrected workbook metadata mapping so Instrument Name cannot populate Instrument Sr. No. or another field.
- Excel reports now preserve the selected instrument's SRC, job, certificate, ULR, customer, asset, serial, and date values.
- Added the company logo to uploaded Excel formats that do not contain a header image.
- Excel and built-in PDF output now use A4 landscape page setup.

## Update 1.5.1 - Newest calibration first
- Calibration queue now lists the newest instruments at the top and older instruments below, matching SRC ordering.
- Calibration workflow, routes, calculations, and data remain unchanged.

## Update 1.5.0 - Third Party instrument outward
- Outward now lists instruments marked `Third Party` for checkbox selection.
- Selected instruments can be submitted into the existing Outward register with SRC, job, instrument, range, asset/serial, customer, and dispatch details populated automatically.
- Added a PDF action for each Outward record.
- Existing manual Outward entry, received workflow, database schema, and other pages remain unchanged.

## Update 1.4.2 - Sequential NABL ULR numbers
- NABL approval now keeps an explicit ULR from the matching NABL Track row.
- When the next NABL instrument has no ULR yet, the numeric body advances while preserving the prefix, zero padding, and trailing letter, for example `CC465126000039487F` to `CC465126000039488F`.
- Existing certificate logic and all non-NABL behavior remain unchanged.

## Update 1.4.1 - NABL certificate number from SRC and Job
- Approval now resolves the NABL Track entry from the instrument's current SRC No. plus Job No. first.
- NABL certificate numbers retain the complete NABL key and use numeric month/year format: `GCPL/<SRC><JOB>/MM/YY`.
- Existing records, NABL Track data, routes, and non-NABL certificate numbering remain unchanged.

## Update 1.4.0 - Instrument delivery challan display
- All Instruments now resolves delivery challan details using exact asset/serial or instrument-plus-customer matching.
- Delivery Challan No. and Challan Date remain `-` when no matching delivery item exists.
- Existing delivery records, routes, database schema, and other dashboard fields are unchanged.

## Update 1.3.9 - Calibration master, calculations, and reports
- Calibration now prefers an active Master Sheet record whose instrument name exactly matches the instrument being calibrated.
- Calibration readings are recalculated server-side using the existing form rules before they are saved, so saved values match the previewed values.
- Instrument-specific Excel templates now receive SRC, job, certificate, ULR, customer, asset, serial, calibration date, due date, and measurement metadata before Excel or PDF generation.
- Existing routes, database schema, report templates, and approval workflows are unchanged.

## Update 1.3.8 - Add Master controls
- Replaced the difficult multi-select interaction with one dropdown per master.
- Added `+ Add Master` to append another dropdown and remove controls for extra rows.
- Existing Master Trace save and edit compatibility is preserved.

## Update 1.3.7 - Multiple Master Trace selection
- Master Trace new and edit forms now use a multi-select dropdown sourced from active Master Sheet instruments.
- Multiple selected masters are saved in the existing Master Trace field; no database migration is required.
- Existing Master Trace records and workflows remain compatible.

## Update 1.3.6 - Remove certificate and ULR suffix
- Generated certificate numbers now use the configured certificate value exactly.
- Generated ULR numbers now use the configured ULR value exactly.
- Removed automatic suffixes such as `0001`; existing records remain unchanged.

## Hotfix 1.3.5 - Advance Job letter correctly
- Fixed the alphabetic sequence converter so latest Job `A` becomes `B`, `B` becomes `C`, and so on.
- Prevents duplicate NABL tracking values such as `8514A` and the resulting save error.

## Hotfix 1.3.4 - Ignore legacy Job prefix
- Job numbering now returns plain alphabetic values `A`, `B`, `C`, `D` and onward.
- Legacy `job_prefix` settings can no longer turn the first job into `AA`.

## Update 1.3.3 - Alphabetic Job sequence
- New company groups start at Job `A`.
- Consecutive entries for the same latest company advance `A`, `B`, `C`, `D` and onward.
- Job numbers are generated server-side so stale form previews cannot save `AA` unexpectedly.

## Hotfix 1.3.2 - Continue from latest numeric SRC
- Fixed stale `src_starting_number` settings causing every new company to receive the same SRC number.
- New company entries now continue from the latest numeric SRC value, for example `8511` -> `8512`.
- Previous SRC records are not modified.

## Update 1.3.1 - Company-driven SRC number preview
- New SRC forms now start with blank SRC and Job fields.
- Entering a company name generates the preview using the sequential company-change rule.
- Clearing the company clears the generated preview values.
- The server continues to generate the final values during save.

## Hotfix 1.3.0 - Sequential SRC numbering by company change
- Reused an SRC number only when the new entry company matches the latest entry.
- A company change now allocates the next SRC number, even if that company existed earlier in the register.
- Job numbering continues to restart at `A` for each new SRC number.

## Hotfix 1.2.9 - NABL Track page render
- Added the missing shared `page_title` template block required by the authenticated base layout.
- No route, database, or business logic changes.

## Update 1.2.8 - NABL Track navigation

- Added the missing NABL Track item to the shared authenticated sidebar.
- The link is visible to users who can view SRC Inward and to super administrators.

Patch: `CMS_Linux_Patch_NABL_Track_Navigation_1.2.8.zip`

## Update 1.2.7 - NABL certificate and ULR assignment

- NABL Track now supports Month, ULR No., Non NABL Cert No., and Status columns from the supplied register format.
- Added a Set Series panel inside NABL Track for certificate and ULR fallback series.
- NABL approvals now take the certificate number from the track using `GCPL/<NABL NO>/<MONTH>/<YEAR>` and take the ULR No. directly from NABL Track when available.
- Used NABL Track rows are marked `USED` and linked to the approved instrument.
- Existing non-NABL approval numbering remains unchanged.

Patch: `CMS_Linux_Patch_NABL_Certificate_ULR_1.2.7.zip`

## Update 1.2.6 - SRC company sequence and master auto-fetch

- SRC creation continues the same SRC number for the same company and assigns the next SRC number when a new company is encountered; the server now remains authoritative even if a stale browser value is submitted.
- Calibration master auto-fetch now prefers an exact Master Instrument Name match to the instrument recorded in the SRC/certificate and replaces an existing stale selection when it does not match.
- Existing non-matching master selections are preserved when no reliable match is available.

Patch: `CMS_Linux_Patch_SRC_Master_AutoFetch_1.2.6.zip`

## Update 1.2.5 - All Instruments calibration dates

- Added `Cal. Date` and `Due Date` columns immediately after Certificate No. in the All Instruments register.
- Values are read from the existing calibration record; no database, route, API, or business logic changes were made.

Patch: `CMS_Linux_Patch_All_Instruments_Cal_Due_Date_1.2.5.zip`

## Update 1.2.4 - Company SRC and All Instruments fields

- New SRC creation now derives the SRC number from the current company name on the server, so changing the company cannot retain the previous company's SRC number.
- SRC editing now refreshes the SRC number when the company is changed, while preserving the existing number when the company is unchanged.
- The SRC form refreshes the company preview while typing and on field change.
- All Instruments now shows Certificate No. and ULR No. from the instrument's calibration record.

Separate patches:
- `CMS_Linux_Patch_SRC_Company_Number_1.2.4.zip`
- `CMS_Linux_Patch_All_Instruments_Certificate_ULR_1.2.4.zip`

The two patches are isolated and can be installed independently.

## Update 1.2.2

- Added a separate `NABL Track` register accessible from the application sidebar.
- Added import support for `NABL FORMAT FOR SOFTWARE ONLY.xlsx`; the importer reads the sheet containing `SRC No`, `Job`, `NABL NO`, `ULR NO.`, and `SRC Date` without modifying the workbook.
- The supplied NABL sheet is automatically imported on first visit when it is present in the application root. It is also included in the Linux patch for client installation.
- NABL numbering for new NABL SRC entries now follows the supplied sheet rule: `NABL No. = SRC No. + Job No.`. Non-NABL numbering and existing SRC workflows remain unchanged.
- Added search across NABL No., SRC No., Job, Company, and ULR No., with read-only register details and controlled workbook import.
- Added the `nabl_tracks` table through the existing additive runtime schema initialization.

Patch: `CMS_Linux_Patch_NABL_Track_1.2.2.zip`

Source note: the workbook's `SOFTWARE UPDATE RECORD` sheet was treated as historical reference material. Its older correction rows were not interpreted as new implementation instructions for this update.

## Update 1.2.1

- Added `Download PDF` to SRC Inward; the export uses the current page filters and the same user visibility rules as the register.
- Calibration now prioritizes an exact Master Instrument Name match when auto-fetching traceable masters.
- Renamed the SRC field to `Least Count / Resolution` without changing stored fields or calculations.
- Calibration remark columns are optional even when an uploaded template marked them as required.
- Generated certificate views and the built-in certificate renderer omit Pass/Fail result columns; the uploaded Excel template itself remains unchanged.
- Certificate PDF generation now tries the uploaded instrument Excel template first, so logos, layout, and columns follow the instrument format whenever Excel/LibreOffice export is available.
- Added Master Trace PDF export alongside Excel export and included Calibration Engineer in Master Trace barcode/print details.

Patch: `CMS_Linux_Patch_Software_Corrections_1.2.1.zip`

## Implemented

- Delivery Challan instrument choices are now scoped to the customer entered in the challan header.
- Delivery Challan item particulars are generated from `Asset Code / Serial No.` and the selected instrument name, keeping the printed item column consistent.
- Calibration UI wording now uses `Least Count` instead of presenting the field as `Resolution`.
- Rejection requires a reason. The reason is stored in the existing `rejection_note` field and remains visible in read-only Approval History.
- Excel result-table detection accepts common header variants such as `Sr No`, `Serial No`, `Std`, `Master`, `Pass/Fail`, and `Remarks`, while still preserving the uploaded workbook layout.

## Verified and intentionally unchanged

- Master auto-fetch is already implemented in the calibration entry flow. It ranks active masters using asset code, serial number, instrument name, discipline, unit, and range, then preselects the best match.
- Multi-item Delivery Challans, PDF generation, printing/download, and remarks already exist and were kept on the existing route/model flow.
- Uploaded Excel templates remain the source of truth for certificate columns and styling. No fixed certificate layout was introduced.
- Existing calibration calculations, approval workflow, database schema, APIs, and permissions were not changed.
- The PPT phrase “touch free from line” and the request for separate Prepared By/Approved By certificate fields are ambiguous against the current data model, so no speculative schema change was made.
- NABL tracking is already represented by the existing SRC/NABL fields and reporting flow; no duplicate tracking model was added.

## Files changed

- `app/templates/delivery/form.html`
- `app/templates/calibration/enter.html`
- `app/templates/calibration/index.html`
- `app/calibration.py`
- `app/templates/calibration/review.html`
- `app/reports.py`

### Update 1.2.1 files

- `app/src.py`
- `app/templates/src/index.html`
- `app/templates/src/form.html`
- `app/calibration.py`
- `app/templates/calibration/enter.html`
- `app/reports.py`
- `app/master_track.py`
- `app/templates/master_track/index.html`
- `app/templates/master_track/barcode.html`

### Update 1.2.2 files

- `app/models.py`
- `app/nabl_track.py`
- `app/src.py`
- `app/__init__.py`
- `app/templates/nabl_track/index.html`
- `app/templates/components/_sidebar.html`
- `NABL FORMAT FOR SOFTWARE ONLY.xlsx`
- `CHANGES.md`

## Verification

- `python -m compileall -q app` passed.
- Patch installer creates a timestamped backup before copying files and restarts `global-cms` when the service exists.
- Python compilation, application startup, route registration, and NABL templates passed in the project virtual environment.

## Revert record

No changes from the PPT patch were reverted. Existing unrelated QZ Tray, label-printing, database, and deployment work was left untouched.
### Update 1.8.5 - Report reference template selection

- Prefer the normalized instrument-specific Excel report template before the parameter-template fallback.
- This makes `digital_vernier_caliper.xlsx` the selected format for Digital Vernier reports, while preserving explicitly assigned certificate templates as the highest priority.
- No routes, APIs, database schema, calibration calculations, or report data mappings were changed.

### Update 1.8.6 - Vernier reference format mapping

- Route all Vernier Caliper instrument records to the supplied `digital_vernier_caliper.xlsx` reference format.
- Preserve explicitly assigned certificate templates as the highest-priority override.
- No routes, APIs, database schema, calibration calculations, or report data mappings were changed.

### Update 1.8.7 - Exact report placement and serial-only challan display

- Corrected fixed-format report field placement so certificate issue date is written only in its value cell and SRC date is written in the reference format's SRC-date cell.
- Prefer the reference Excel layout for PDF generation whenever an instrument template exists; do not silently fall back to the older custom certificate layout.
- All Instruments now displays a delivery challan only when the challan item matches the instrument serial number. Asset-code-only and instrument-name-only matches are ignored.
- No database schema, routes, APIs, calibration calculations, or unrelated workflows were changed.

### Update 1.8.8 - Delivery challan serial persistence

- Delivery Challan rows now persist a real instrument serial number before asset code when an instrument is selected.
- The Delivery Challan form now prefills serial number rather than asset code for the All Instruments match key.
- Existing challan records are unchanged; records without a matching serial remain hidden by the serial-only display rule.
### Update 1.8.9 - Challan match priority correction

- A real serial-number match now takes priority over customer-name differences in older challan records.
- Instruments with placeholder serial values (`-` or `null`) now match only an exact instrument name in the challan item.
- Asset-code-only and unrelated instrument-name matches remain excluded.
### Update 1.9.0 - Prevent cross-customer legacy challan matches

- Structured challan items with an exact `Instrument:` value continue to match placeholder-serial instruments.
- Older bare-text challan items now require the challan customer to match the instrument customer.
- Prevents a HAIER challan such as `1628` from appearing against an LG instrument with the same name.
- ## Update 1.9.9 - Optimized report header and footer images

  - Reduced excess white space between the reference header and certificate title in Excel and PDF reports.
  - Removed the red GC seal and QR image from report footers while retaining both signature images.
  - Kept the existing report data layout, A4 portrait output, and instrument-specific fields unchanged.

## Update 1.9.10 - Tightened header and removed footer signatures

- Collapsed unused header spacer rows in Excel reports and tightened the PDF title position.
- Removed calibrated-by and authorised-by signature images from both report formats.
- Retained footer labels, names, format number, issue number, and issue date.

## Update 1.9.11 - Live instrument master autofetch

- Calibration now selects the active traceability master that best matches the current live instrument.
- Matching considers instrument name variants, make, model, range, discipline, unit, asset code, and serial number.
- Other calibration fields, readings, and submission behavior remain unchanged.

## Update 1.9.12 - Configurable CC number and structured report header

- Added a CC Number field in Settings, defaulting to `CC-3640` for existing installations.
- Excel and PDF report headers now read the CC number from Settings and use larger, aligned GC/NABL logos.
- Fixed the certificate workbook mapping so `SRC Date` is explicitly shown beside its date.
- Existing calibration, report body, and prior fixes remain unchanged.

## Update 1.9.13 - Approval identifiers and company fallback

- Approval now always builds NABL certificate numbers from the current instrument SRC and job number.
- Stale tracking links can no longer replace the current SRC/job identifier.
- Approval always assigns a ULR fallback when the current NABL track has no ULR.
- Reports use the instrument customer or vendor company and restore the fixed customer block when a template leaves it blank.

## Update 1.9.14 - Slightly enlarged report header branding

- Increased only the GC logo, company-information banner, and NABL logo sizes in Excel and PDF headers.
- Certificate data, numbering, ULR, body layout, and footer behavior remain unchanged.

## Update 1.9.15 - Full-width structured report header

- Applied the supplied company header styling with larger company information and contact row.
- Expanded the header band and placed the certificate title directly below it in Excel and PDF output.
- Kept all certificate data, numbering, ULR, body fields, and footer behavior unchanged.

## Update 1.9.16 - NABL logo alignment

- Shifted only the NABL logo slightly to the right in Excel and PDF report headers.

## Update 1.9.17 - Delivery Challan table spacing

- Reduced the SR No. column width and gave the reclaimed space to item particulars.
- Suppressed only empty or placeholder `Asset/Serial` prefixes; real asset/serial values remain visible.

## Update 1.9.18 - Delivery Challan asset display cleanup

- Removed stale or name-only `Asset/Serial` prefixes from challan output, including trailing placeholder text.
- Prevented an instrument name duplicated as an asset code from being stored as `Asset/Serial`.

## Update 1.9.19 - Content-driven Delivery Challan table

- Replaced fixed six-row table stretching with compact content-based row heights.
- Applied 8% / 60% / 12% / 20% widths for Sr. No., particulars, quantity, and remarks.
- Centered table headings and quantities, retained wrapping, and paginated complete rows without changing the existing header or footer sections.

## Update 1.9.20 - Delivery Challan border alignment

- Reused the item-table particulars/quantity boundary for the upper customer/challan divider.
- Kept all other table, PDF, data, and pagination behavior unchanged.

## Update 1.9.21 - Branded Instrument Outward PDF

- Rebuilt only the Instrument Outward PDF presentation using the existing Delivery Challan header and border styling.
- Added a compact dynamic instrument-details table with wrapped values, aligned borders, and page handling for long content.
- Delivery Challan output and all Outward data, routes, models, and business logic remain unchanged.

## Update 1.9.22 - Instrument Outward PDF alignment polish

- Enlarged and repositioned only the Outward header logo while preserving its aspect ratio and tagline.
- Made the Instrument Details heading a single merged cell without internal dividers.
- Removed the duplicate header/table join line and kept all details-table borders consistently aligned.
- Sized the Outward title text to fit completely inside the existing title box.

## Update 1.9.23 - Delivery Challan register pagination

- Added server-side pagination to the Delivery Challan register with 10 records per page.
- Preserved existing sorting and active filters in page navigation, including automatic page correction when results change.


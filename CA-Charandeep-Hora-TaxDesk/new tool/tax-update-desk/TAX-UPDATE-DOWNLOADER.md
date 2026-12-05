# CBDT tax update downloader

The downloader collects **notifications, circulars, and press release PDFs** listed by the official CBDT site for **1 April 2026 through 4 December 2026**, inclusive.

## Run it on Windows

1. Install Python 3.10 or newer if it is not already installed.
2. Double-click `Run-Tax-Update-Downloader.bat`.
3. The first run installs the Python package and Chromium browser used by the downloader. It opens each official listing and saves notification PDFs in `IncomeTaxNotifications`, circular archive PDFs in `IncomeTaxNotifications\circulars`, and press release PDFs in `IncomeTaxNotifications\press_releases`.
4. Review `IncomeTaxNotifications\manifest.csv` for the document type, source, publication date, title, official PDF link, filename, and download status.

The browser window is shown while the downloader runs. The tool uses the site's published dates and PDF links, and stops paging each listing once it reaches entries older than the requested start date. Existing non-empty PDFs are left in place on a repeat run. Circular archive titles containing “instruction” or “order” are labelled as those document types in the manifest.

## Change the date range

Open `Run-Tax-Update-Downloader.bat` in Notepad and edit the two values after `--from-date` and `--to-date`. Keep the `YYYY-MM-DD` format.

## Notes

- Sources: [CBDT Notifications](https://www.incometaxindia.gov.in/en/notifications), [CBDT Circulars](https://www.incometaxindia.gov.in/circulars), and [CBDT Press Releases](https://www.incometaxindia.gov.in/press-release).
- The official site provides a separate public listing for circulars and a separate listing for press releases. Orders and instructions appear within the circular archive when the site lists them there; a separate complete orders or instructions archive was not identified. The tool therefore does not claim to capture standalone items outside these official listings.
- A page layout change at the source may require a small update to the downloader. Failed items are listed in the manifest rather than silently treated as downloaded.
- The downloader only saves documents that the CBDT pages list with a publication date in the selected range; it does not infer dates from notification numbers.

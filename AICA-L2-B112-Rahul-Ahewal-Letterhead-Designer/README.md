# Letterhead Designer

A browser-based tool for Chartered Accountants and small firms to design their own letterhead and write letters on it, then print, save as PDF or export to Word. Nothing to install and no account needed: every template and draft stays in the user's own browser.

Built by **CA Rahul Ahewal** as the capstone project for the **AICA Level 2** programme (Batch 112).

## The problem

Most small CA offices keep their letterhead as a Word file that someone once designed. Changing a partner's name, a new branch or a GSTIN means editing a fragile layout by hand, and letters sent to clients and departments often look different from one person to the next. Paying a designer for every change is slow and costly.

## What the tool does

The app has two modes, switched from the top bar.

**1. Letterhead Designer**
- Ready-made header and footer layouts made for CA firms: Logo Left · Details Right, Centered Name, ICAI Badge · Firm, Corporate Blue, Classic Serif, Two-row Header, Three Columns and more
- A block library to add pieces one by one: Firm Details, Partner Details, GST / PAN Block, Registration Details, Branch Offices, Contact Block, QR Code, Logo, Confidentiality Notice, Disclaimer, lines and decorative dividers
- Drag, resize, group, duplicate, hide and reorder every element on the page
- Text styling with 30+ fonts (recent and favourite fonts remembered), size, colour, bold, italic and alignment
- Header and footer backgrounds: solid colour, gradient, pattern or image, with opacity control
- Page setup: A4 or Letter, portrait or landscape, margins, header and footer height
- Show the header or footer on all pages, on the first page only, or on every page except the first
- Page numbers in header or footer (1 / Page 1 / Page 1 of 3), left, centre or right
- Signature area with an uploaded signature image or a signature line
- Save several templates (for example one per firm or entity) and switch between them

**2. Document Editor**
- Write the letter directly on the chosen letterhead, with a word-processor style toolbar: fonts, sizes, colours, highlight, lists, alignment, tables
- Paste from Word or email is cleaned up automatically
- Work is saved automatically in the browser
- Undo and redo (Ctrl+Z / Ctrl+Y)

**Output**
- **Print Preview** showing the real pages, with the letter split across pages and the header and footer on each page as set
- **Print / Save as PDF** (Ctrl+P)
- **Export as Word (.docx)** with the letterhead placed in the Word header and footer, so the file can still be edited in MS Word

## Technology

| Part | Used |
|---|---|
| Framework | React 19, TanStack Start / Router, TypeScript |
| Build | Vite |
| Styling | Tailwind CSS, shadcn/ui (Radix UI) components |
| Word export | `docx` library |
| Storage | Browser localStorage (no server, no database) |
| Built with | Lovable (AI app builder) |

## How to run it

You need **Node.js 20 or later** (https://nodejs.org).

```
npm install
npm run dev
```

Then open the address shown in the terminal (usually http://localhost:8080 or http://localhost:3000) in Chrome or Edge.

To make a production build:

```
npm run build
npm run preview
```

## How to use it

1. Open **Letterhead Designer** mode.
2. Pick a header layout and a footer layout from the right panel, or start blank and add blocks.
3. Click any element to edit its text, font and colour; drag it to move, use the corners to resize.
4. Upload your firm logo (keep it under about 500 KB) and, if you like, a signature image.
5. Set page size, margins and where the header, footer and page numbers should appear.
6. Save the template.
7. Switch to **Document Editor**, write or paste the letter.
8. Use **Print Preview** to check, then **Print / Save as PDF** or **Export as Word**.

## Folder structure

```
src/
  routes/                 page routes (index.tsx is the app)
  components/letterhead/  designer canvas, document editor, toolbars, side panels
  components/ui/          shared UI components (shadcn/ui)
  lib/letterhead/
    types.ts              data model for templates, boxes, page setup
    presets.ts            ready-made header and footer layouts
    blocks.ts             block library
    context.tsx           app state, undo/redo, selection
    print.ts              paginated print and preview
    docx-export.ts        Word export
    storage.ts            saving templates and drafts in the browser
```

## Privacy

All templates, logos and letters are stored only in the user's browser on their own computer. Nothing is uploaded to any server. Clearing the browser's site data removes them.

## Known limitations

- Because data lives in the browser, templates do not move automatically to another computer or browser.
- Very large logo or background images can fill the browser's storage; keep images small.
- Google Fonts need an internet connection; without it the browser falls back to a standard font.

## Author

CA Rahul Ahewal, Chartered Accountant, Greater Delhi Area
AICA Level 2, Batch 112

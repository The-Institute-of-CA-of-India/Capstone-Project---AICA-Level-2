const units = 'actual|units?|hundreds?|thousands?|lakhs?|lacs?|crores?|millions?|billions?';
const amount = String.raw`(?:(?:INR|Rs\.?|₹)[ \t]*)?(?:[+−-]?\d[\d,]*(?:\.\d+)?|\(\d[\d,]*(?:\.\d+)?\))`;
const period = String.raw`(?:FY[ \t]*)?\d{4}[ \t]*[-–/][ \t]*(?:\d{4}|\d{2})`;
const date = String.raw`\d{1,2}[-/]\d{1,2}[-/]\d{4}`;

// Match explicitly labelled amounts. Keep the report's units and any converted value.
const figureRows = new RegExp(
  String.raw`^[ \t]*(?:\d+[ \t]*\.[ \t]*)?(?:Illustrative[ \t]+)?` +
  String.raw`(Gross[ \t]+Turnover(?:[ \t]*\/[ \t]*Gross\s+Receipts?)?|(?:Average[ \t]+)?(?:Annual[ \t]+)?(?:Financial[ \t]+)?Turnover|Net[ \t-]*Worth|Shareholders?[’']?[ \t]+Funds?(?:[ \t]*\/[ \t]*Owners?[’']?\s+Funds?)?|Owners?[’']?[ \t]+Funds?)` +
  String.raw`(?:[ \t]+(?:for[ \t]+)?(${period}))?(?:[ \t]+as[ \t]+(?:at|of|on)[ \t]+(${date}))?(?:[ \t]*:[ \t\n]*|[ \t\n]+)` +
  String.raw`(${amount})(?:[ \t]*(\((?:${units})\)|(?:${units})\b)(?:[ \t]+(${amount}))?)?[ \t]*(?=\r?$)`,
  'gim',
);
const yearRows = new RegExp(
  String.raw`^[ \t]*(?:\d+[ \t]*\.[ \t]*)?Financial[ \t]+Year[ \t]*:?[ \t\n]+` +
  String.raw`(${date}[ \t]*[-–][ \t]*${date}|${period})[ \t]*(?=\r?$)`,
  'gim',
);

export function tenderFinancials(financial) {
  if (typeof financial !== 'string' || !financial) return '';
  const figures = [...financial.matchAll(figureRows)].map(match => {
    const [, label, year, asOf, value, unit, converted] = match;
    const periodLabel = year ? ' ' + year : asOf ? ' as of ' + asOf : '';
    // Shareholder funds can be relevant to a tender but are not a certified net worth figure.
    const figure = value.replace(/[ \t]+/g, ' ') + (unit ? ' ' + unit : '');
    const convertedLabel = converted ? ' (converted value ' + converted + ')' : '';
    return { index: match.index, text: label.replace(/\s+/g, ' ') + periodLabel + ': ' + figure + convertedLabel };
  });
  if (!figures.length) return '';
  const years = [...financial.matchAll(yearRows)].map(match => ({ index: match.index, text: 'Financial year: ' + match[1] }));
  return [...years, ...figures].sort((a, b) => a.index - b.index).map(row => row.text).join('\n');
}

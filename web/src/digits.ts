const BN='০১২৩৪৫৬৭৮৯';
export const asciiDigits=(s:string)=>s.replace(/[০-৯]/g,c=>String(BN.indexOf(c)));
/** An amount as people type it: Bangla digits, "1,500" or "1,50,000". Any other use of a comma is left for the parser to refuse. */
export const plainAmount=(s:string)=>{const v=asciiDigits(s).trim();return /^\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?$/.test(v)?v.replaceAll(',',''):v;};

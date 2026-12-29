/** Typed money: a comma counts only in a grouping place, Indian "12,34,567" or Western "1,234,567" (review, 29 Dec 2026): "4500,50" is NOT 4,50,050 and "4,5" is NOT 45. Test the text with the rupee sign and spaces taken out and the commas still in. */
export const GROUPED = /^(?!\d{3}_)(\d+|\d{1,3}([,_])\d{3}(\2\d{3})*|\d{1,2}([,_])\d{2}(\4\d{2})*\4\d{3})(\.\d*)?$/;

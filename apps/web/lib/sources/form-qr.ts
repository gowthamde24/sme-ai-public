import qrcode from "qrcode-generator";

import type { FormQr } from "./types";

/** The empty border a scanner needs around the code, in modules (the QR standard asks for four). */
const QUIET = 4;

/**
 * The QR code of the shop's own hosted form, made HERE on the server so no page carries an encoder. SERVER ONLY: never import this file from a component (test: form-qr.test.ts).
 * What comes back is plain numbers and moves for one <path> (no markup), so nothing from the API is ever drawn as HTML. The code holds exactly `link`; anything that is not a plain https link gives no code.
 */
export function formQr(link: string | null): FormQr | null {
  if (!link || !/^https:\/\/[\x21-\x7e]+$/.test(link) || !URL.canParse(link)) return null;
  try {
    const code = qrcode(0, "M"); // 0 = the smallest size that fits; M = still read with about 15% of it dirty or torn
    code.addData(link, "Byte");
    code.make();
    const n = code.getModuleCount();
    let path = "";
    for (let row = 0; row < n; row++) {
      for (let col = 0; col < n; col++) {
        if (!code.isDark(row, col)) continue;
        const from = col;
        while (col + 1 < n && code.isDark(row, col + 1)) col++;
        path += `M${from + QUIET} ${row + QUIET}h${col - from + 1}v1h-${col - from + 1}z`;
      }
    }
    return { size: n + QUIET * 2, path };
  } catch {
    return null; // a link too long for a code: the link itself is still there to copy
  }
}

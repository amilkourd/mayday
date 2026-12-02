// The line a visitor can phone to talk to Mayday as a resident would. Empty: the front door shows no number.
export const CALL_NUMBER = "+12018751724";

/** Spaces a number for reading: US and French numbers are grouped, others are shown as written. */
export function prettyNumber(n: string) {
  const us = n.match(/^\+1(\d{3})(\d{3})(\d{4})$/);
  if (us) return `+1 ${us[1]} ${us[2]} ${us[3]}`;
  const fr = n.match(/^\+33(\d)(\d{2})(\d{2})(\d{2})(\d{2})$/);
  return fr ? `+33 ${fr.slice(1).join(" ")}` : n;
}

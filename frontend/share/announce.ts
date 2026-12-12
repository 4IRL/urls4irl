// The share screen's single polite live region, plus the string template helper.

export function announce(text: string): void {
  const region = document.getElementById("ShareLiveRegion");
  if (region) region.textContent = text;
}

/** Fills `{name}`-style placeholders in a bridged string: `fmt(template)({ name })`. */
export function fmt(
  template: string,
): (vars: Record<string, string | number>) => string {
  return (vars) =>
    template.replace(/\{(\w+)\}/g, (match, key: string) =>
      key in vars ? String(vars[key]) : match,
    );
}

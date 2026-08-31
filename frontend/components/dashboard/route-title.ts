/**
 * Maps the current pathname to the title shown in the dashboard topbar.
 * Returns the page label, falling back to "Investment Tracker".
 */
const TITLES: Array<[RegExp, string]> = [
  [/^\/dashboard\/holdings(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/accounts(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/assets(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/transactions(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/imports(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/ppf(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/gold(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/goals(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/tax(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/advisor(\/.*)?$/, "Investment Tracker"],
  [/^\/dashboard\/?$/, "Investment Tracker"],
];

export function resolveTitle(pathname: string): string {
  for (const [pattern, title] of TITLES) {
    if (pattern.test(pathname)) return title;
  }
  return "Investment Tracker";
}

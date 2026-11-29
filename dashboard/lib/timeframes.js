// Keep the defaults the same as cryptosignals/timeframes.py.
export const STRATEGIES = {
  "2h": "intraday-2h",
  "4h": "intraday-4h",
  "12h": "intraday-12h",
  "1d": "combined-swing",
};
export const DEFAULT_LIMITS = { "2h": 3, "4h": 3, "12h": 2, "1d": 10 };
export const MAX_LIMIT = 20;

export const isTimeframe = (value) => Object.hasOwn(STRATEGIES, value);

export function validLimit(value) {
  return Number.isInteger(value) && value >= 0 && value <= MAX_LIMIT;
}

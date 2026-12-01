export function describeCron(expr: string): string {
  const parts = expr.trim().split(/\s+/);
  if (parts.length !== 5) {
    return 'Enter a standard 5-field cron expression (min hour day month weekday)';
  }
  const [min, hour, dom, mon, dow] = parts;

  if (expr.trim() === '* * * * *') return 'Every minute';
  if (
    min.startsWith('*/') &&
    hour === '*' &&
    dom === '*' &&
    mon === '*' &&
    dow === '*'
  ) {
    return `Every ${min.slice(2)} minutes`;
  }
  if (
    min === '0' &&
    hour === '*' &&
    dom === '*' &&
    mon === '*' &&
    dow === '*'
  ) {
    return 'Every hour at minute 0';
  }
  if (
    min === '0' &&
    hour.startsWith('*/') &&
    dom === '*' &&
    mon === '*' &&
    dow === '*'
  ) {
    return `Every ${hour.slice(2)} hours`;
  }
  if (
    dom === '*' &&
    mon === '*' &&
    dow === '*' &&
    /^\d+$/.test(min) &&
    /^\d+$/.test(hour)
  ) {
    return `Daily at ${hour.padStart(2, '0')}:${min.padStart(2, '0')}`;
  }
  if (
    dom === '*' &&
    mon === '*' &&
    dow === '1-5' &&
    /^\d+$/.test(min) &&
    /^\d+$/.test(hour)
  ) {
    return `Weekdays (Mon–Fri) at ${hour.padStart(2, '0')}:${min.padStart(2, '0')}`;
  }
  return `Cron: ${min} ${hour} ${dom} ${mon} ${dow}`;
}

export function isValidCronSyntax(expr: string): boolean {
  const parts = expr.trim().split(/\s+/);
  if (parts.length !== 5) return false;
  const fieldRegex = /^(\*|(\*\/\d+)|(\d+(-\d+)?(,\d+(-\d+)?)*))$/;
  return parts.every((p) => fieldRegex.test(p));
}

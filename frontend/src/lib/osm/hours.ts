/**
 * Fork: OpenStreetMap `opening_hours` for reading, one line per group of days.
 *
 * Only the common shape is read: rules separated by `;`, each a day list (`Mo-Fr`, `Sa,Su`, `PH`)
 * followed by time ranges (`09:00-17:00,18:00-22:00`) or `off`, or the whole value `24/7`.
 * Anything else (months, weeks, sunrise, comments, …) returns null, and the page shows the
 * value exactly as OSM has it rather than guessing.
 */

const DAY_NAMES: Record<string, string> = {
	Mo: 'Mon',
	Tu: 'Tue',
	We: 'Wed',
	Th: 'Thu',
	Fr: 'Fri',
	Sa: 'Sat',
	Su: 'Sun',
	PH: 'Holidays'
};

const DAY = '(?:Mo|Tu|We|Th|Fr|Sa|Su|PH)';
const DAY_PART = new RegExp(`^${DAY}(?:-${DAY})?$`);
const TIME_RANGE = /^([01]\d|2[0-4]):([0-5]\d)-([01]\d|2[0-4]):([0-5]\d)\+?$/;

export type HoursLine = { days: string; times: string[] | 'closed' };

function dayLabel(part: string): string {
	const [from, to] = part.split('-');
	if (!to) return DAY_NAMES[from];
	// A full week reads better as "Every day".
	if (from === 'Mo' && to === 'Su') return 'Every day';
	return `${DAY_NAMES[from]}–${DAY_NAMES[to]}`;
}

/**
 * The readable lines, or null when the value is not in the common shape.
 * `formatTime` turns "HH:MM" into the viewer's own time format.
 */
export function readOpeningHours(
	value: string | null | undefined,
	formatTime: (hhmm: string) => string
): HoursLine[] | 'always' | null {
	const text = value?.trim();
	if (!text) return null;
	if (text === '24/7') return 'always';

	const lines: HoursLine[] = [];
	for (const rule of text
		.split(';')
		.map((part) => part.trim())
		.filter(Boolean)) {
		// A rule without days ("10:00-18:00") applies to every day.
		const match = /^(?:([A-Za-z,\- ]+?)\s+)?(off|closed|[\d:,+\- ]+)$/.exec(rule);
		if (!match) return null;
		const dayParts = (match[1] ?? 'Mo-Su').split(',').map((part) => part.trim());
		if (!dayParts.every((part) => DAY_PART.test(part))) return null;
		const days = dayParts.map(dayLabel).join(', ');
		const timesText = match[2].trim();
		if (timesText === 'off' || timesText === 'closed') {
			lines.push({ days, times: 'closed' });
			continue;
		}
		const times: string[] = [];
		for (const range of timesText.split(',').map((part) => part.trim())) {
			const time = TIME_RANGE.exec(range);
			if (!time) return null;
			const open = `${time[1]}:${time[2]}`;
			const close = `${time[3] === '24' ? '00' : time[3]}:${time[4]}`;
			times.push(`${formatTime(open)} – ${formatTime(close)}`);
		}
		lines.push({ days, times });
	}
	return lines.length ? lines : null;
}

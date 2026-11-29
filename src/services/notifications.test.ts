import { describe, expect, it } from 'vitest';
import { CITY_PRESETS } from '../data/airData';
import { buildSlotNotificationMessage, DEFAULT_NOTIFICATION_PREFS } from './notifications';

describe('notifications message builder', () => {
  const delhi = CITY_PRESETS.find((c) => c.id === 'delhi')!;

  it('builds morning high-smog and afternoon clean-window check-in messages', () => {
    const morning = buildSlotNotificationMessage(
      DEFAULT_NOTIFICATION_PREFS.slots[0],
      delhi.hourly,
      '1:00 PM – 2:00 PM'
    );
    expect(morning.aqi).toBeGreaterThan(200);
    expect(morning.body).toContain('N95');

    const afternoon = buildSlotNotificationMessage(
      DEFAULT_NOTIFICATION_PREFS.slots[1],
      delhi.hourly,
      '1:00 PM – 2:00 PM'
    );
    expect(afternoon.body).toContain('Cleanest air of the day');
  });
});

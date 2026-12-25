import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/utils/date_formatter.dart';

void main() {
  group('DateFormatter', () {
    test('parses ISO strings and DateTime values', () {
      expect(DateFormatter.parse('2026-12-20T08:30:00Z'), isA<DateTime>());
      final now = DateTime(2026, 12, 20);
      expect(DateFormatter.parse(now), now);
      expect(DateFormatter.parse(null), isNull);
      expect(DateFormatter.parse('not-a-date'), isNull);
    });

    test('formats with friendly patterns and falls back to a dash', () {
      expect(DateFormatter.date('2026-12-20T08:30:00'), '20 Dec 2026');
      expect(DateFormatter.time('2026-12-20T08:30:00'), '08:30');
      expect(
        DateFormatter.dateTime('2026-12-20T08:30:00'),
        '20 Dec 2026, 08:30',
      );
      expect(DateFormatter.date(null), '—');
    });

    test('isoDate produces a sortable date key', () {
      expect(DateFormatter.isoDate(DateTime(2026, 1, 5)), '2026-01-05');
    });
  });
}

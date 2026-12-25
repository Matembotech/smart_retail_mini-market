import 'package:intl/intl.dart';

/// Date/time display helpers for receipts, reports and audit trails.
abstract final class DateFormatter {
  static DateTime? parse(Object? value) {
    if (value == null) return null;
    if (value is DateTime) return value;
    final text = value.toString().trim();
    if (text.isEmpty) return null;
    return DateTime.tryParse(text);
  }

  /// Formats [value] using English month/day names.
  ///
  /// Defaults to `en_US`, whose symbols ship with `intl` without requiring
  /// `initializeDateFormatting`. Callers passing another locale (for example
  /// `sw` for Swahili) must initialise its symbols first (Flutter's
  /// `GlobalMaterialLocalizations` does this for the active locale).
  static String dateTime(
    Object? value, {
    String pattern = 'dd MMM yyyy, HH:mm',
    String locale = 'en_US',
  }) {
    final parsed = parse(value);
    if (parsed == null) return '—';
    return DateFormat(pattern, locale).format(parsed.toLocal());
  }

  static String date(Object? value) => dateTime(value, pattern: 'dd MMM yyyy');

  static String time(Object? value) => dateTime(value, pattern: 'HH:mm');

  static String isoDate(DateTime value) =>
      DateFormat('yyyy-MM-dd').format(value);
}

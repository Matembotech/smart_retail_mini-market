import 'package:intl/intl.dart';

/// Formats monetary values using Tanzanian shilling conventions (`TZS 6,500`).
///
/// The backend sends money as decimal strings; the formatter accepts strings,
/// numbers or `null` without throwing.
abstract final class MoneyFormatter {
  static String format(
    Object? amount, {
    String currencyCode = 'TZS',
    bool showDecimals = false,
  }) {
    final value = toDouble(amount);
    if (value == null) return '—';
    final needsDecimals = showDecimals || (value * 100).round() % 100 != 0;
    final formatter = NumberFormat.currency(
      locale: 'en',
      symbol: '$currencyCode ',
      decimalDigits: needsDecimals ? 2 : 0,
    );
    return formatter.format(value);
  }

  static String formatPlain(Object? amount, {int decimalDigits = 0}) {
    final value = toDouble(amount);
    if (value == null) return '—';
    return NumberFormat.decimalPatternDigits(
      locale: 'en',
      decimalDigits: decimalDigits,
    ).format(value);
  }

  /// Parses decimal strings / ints / doubles into a double, or `null`.
  static double? toDouble(Object? amount) {
    if (amount == null) return null;
    if (amount is num) return amount.toDouble();
    final text = amount.toString().trim().replaceAll(',', '');
    if (text.isEmpty) return null;
    return double.tryParse(text);
  }
}

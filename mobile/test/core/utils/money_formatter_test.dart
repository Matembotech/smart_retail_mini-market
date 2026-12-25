import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/utils/money_formatter.dart';

void main() {
  group('MoneyFormatter', () {
    test('formats whole shilling amounts without decimals', () {
      expect(MoneyFormatter.format(6500), 'TZS 6,500');
      expect(MoneyFormatter.format('6500.00'), 'TZS 6,500');
      expect(MoneyFormatter.format('1500000'), 'TZS 1,500,000');
    });

    test('keeps decimals when the amount has cents', () {
      expect(MoneyFormatter.format('6500.50'), 'TZS 6,500.50');
      expect(MoneyFormatter.format('12.5'), 'TZS 12.50');
      expect(MoneyFormatter.format(6500, showDecimals: true), 'TZS 6,500.00');
    });

    test('renders an em dash for missing or invalid amounts', () {
      expect(MoneyFormatter.format(null), '—');
      expect(MoneyFormatter.format('not-a-number'), '—');
      expect(MoneyFormatter.format(''), '—');
    });

    test('supports alternative currency codes', () {
      expect(MoneyFormatter.format(2500, currencyCode: 'USD'), 'USD 2,500');
    });

    test('formatPlain groups digits with configurable precision', () {
      expect(MoneyFormatter.formatPlain('1234567'), '1,234,567');
      expect(MoneyFormatter.formatPlain('12.5', decimalDigits: 2), '12.50');
      expect(MoneyFormatter.formatPlain(null), '—');
    });

    test('toDouble parses strings with separators', () {
      expect(MoneyFormatter.toDouble('1,234.50'), 1234.5);
      expect(MoneyFormatter.toDouble(42), 42.0);
      expect(MoneyFormatter.toDouble(null), isNull);
      expect(MoneyFormatter.toDouble('  '), isNull);
    });
  });
}

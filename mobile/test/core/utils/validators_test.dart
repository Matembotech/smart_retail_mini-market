import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/utils/validators.dart';

void main() {
  group('Validators.required', () {
    test('rejects blank values with the field name', () {
      expect(
        Validators.required(null, field: 'Full name'),
        'Full name is required.',
      );
      expect(Validators.required('   '), 'This field is required.');
    });

    test('accepts non-blank values', () {
      expect(Validators.required('Asha'), isNull);
    });
  });

  group('Validators.identifier', () {
    test('accepts usernames, emails and phone numbers', () {
      expect(Validators.identifier('asha'), isNull);
      expect(Validators.identifier('asha@example.com'), isNull);
      expect(Validators.identifier('+255700000000'), isNull);
    });

    test('rejects missing and too-short identifiers', () {
      expect(Validators.identifier(''), contains('required'));
      expect(Validators.identifier('ab'), contains('at least 3'));
    });
  });

  group('Validators.email', () {
    test('accepts valid emails', () {
      expect(Validators.email('owner@shop.co.tz'), isNull);
    });

    test('rejects invalid emails', () {
      expect(Validators.email(''), 'Email is required.');
      expect(Validators.email('owner@shop'), 'Enter a valid email address.');
      expect(
        Validators.email('owner shop@x.com'),
        'Enter a valid email address.',
      );
    });
  });

  group('Validators.phone', () {
    test('accepts local and international formats with optional spaces', () {
      expect(Validators.phone('+255 700 000 000'), isNull);
      expect(Validators.phone('0712345678'), isNull);
    });

    test('rejects missing or malformed numbers', () {
      expect(Validators.phone(null), 'Phone number is required.');
      expect(Validators.phone('12345'), 'Enter a valid phone number.');
      expect(Validators.phone('+255-700-000'), 'Enter a valid phone number.');
    });
  });

  group('Validators.password', () {
    test('enforces 8..128 characters', () {
      expect(Validators.password(''), 'Password is required.');
      expect(Validators.password('short'), contains('at least 8'));
      expect(Validators.password('a' * 129), 'Password is too long.');
      expect(Validators.password('TempPass123!@#'), isNull);
    });

    test('confirmPassword requires an exact match', () {
      expect(
        Validators.confirmPassword(null, 'secret'),
        'Confirm your password.',
      );
      expect(Validators.confirmPassword('secret', 'secret'), isNull);
      expect(
        Validators.confirmPassword('secreT', 'secret'),
        'Passwords do not match.',
      );
    });
  });

  group('Validators.fullName', () {
    test('requires at least two characters', () {
      expect(Validators.fullName(' '), 'Full name is required.');
      expect(Validators.fullName('A'), contains('at least 2'));
      expect(Validators.fullName('Asha Juma'), isNull);
    });
  });
}

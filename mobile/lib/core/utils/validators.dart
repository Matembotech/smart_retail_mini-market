/// Client-side form validators aligned with backend identity rules.
abstract final class Validators {
  static final RegExp _email = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');
  static final RegExp _phone = RegExp(r'^\+?[0-9]{9,15}$');

  static String? required(String? value, {String field = 'This field'}) {
    if (value == null || value.trim().isEmpty) return '$field is required.';
    return null;
  }

  static String? identifier(String? value) {
    final missing = required(value, field: 'Username, email or phone');
    if (missing != null) return missing;
    if (value!.trim().length < 3) return 'Enter at least 3 characters.';
    return null;
  }

  static String? email(String? value) {
    if (value == null || value.trim().isEmpty) return 'Email is required.';
    if (!_email.hasMatch(value.trim())) return 'Enter a valid email address.';
    return null;
  }

  static String? phone(String? value) {
    if (value == null || value.trim().isEmpty) {
      return 'Phone number is required.';
    }
    final normalized = value.trim().replaceAll(' ', '');
    if (!_phone.hasMatch(normalized)) return 'Enter a valid phone number.';
    return null;
  }

  static String? password(String? value) {
    if (value == null || value.isEmpty) return 'Password is required.';
    if (value.length < 8) return 'Password must be at least 8 characters.';
    if (value.length > 128) return 'Password is too long.';
    return null;
  }

  static String? confirmPassword(String? value, String original) {
    if (value == null || value.isEmpty) return 'Confirm your password.';
    if (value != original) return 'Passwords do not match.';
    return null;
  }

  static String? fullName(String? value) {
    final missing = required(value, field: 'Full name');
    if (missing != null) return missing;
    if (value!.trim().length < 2) return 'Enter at least 2 characters.';
    return null;
  }
}

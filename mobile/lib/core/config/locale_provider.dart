import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../storage/key_value_store.dart';

/// Persists the user's preferred app language (`en` or `sw`).
class LocaleController extends Notifier<Locale> {
  static const String storageKey = 'app_locale';

  @override
  Locale build() {
    Future.microtask(_restore);
    return const Locale('en');
  }

  Future<void> _restore() async {
    try {
      final saved = await ref.read(keyValueStoreProvider).read(storageKey);
      if (saved == 'sw' || saved == 'en') {
        state = Locale(saved!);
      }
    } catch (_) {
      // Keep default English locale.
    }
  }

  Future<void> setLocale(Locale locale) async {
    if (locale.languageCode != 'en' && locale.languageCode != 'sw') return;
    state = locale;
    try {
      await ref
          .read(keyValueStoreProvider)
          .write(storageKey, locale.languageCode);
    } catch (_) {
      // In-memory switch still succeeds.
    }
  }

  Future<void> toggle() {
    final next = state.languageCode == 'sw'
        ? const Locale('en')
        : const Locale('sw');
    return setLocale(next);
  }
}

final localeControllerProvider = NotifierProvider<LocaleController, Locale>(
  LocaleController.new,
);

/// Compact pill button allowing users to switch between English and Swahili.
class LanguageToggleButton extends ConsumerWidget {
  const LanguageToggleButton({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final locale = ref.watch(localeControllerProvider);
    final isSwahili = locale.languageCode == 'sw';
    return TextButton(
      onPressed: () => ref.read(localeControllerProvider.notifier).toggle(),
      child: Text(isSwahili ? 'EN' : 'SW'),
    );
  }
}

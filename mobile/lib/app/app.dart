import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../core/design/app_theme.dart';
import '../features/auth/application/permission_providers.dart';
import '../features/notifications/application/notification_providers.dart';
import '../l10n/generated/app_localizations.dart';
import 'router.dart';

class SmartRetailApp extends ConsumerStatefulWidget {
  const SmartRetailApp({super.key});

  @override
  ConsumerState<SmartRetailApp> createState() => _SmartRetailAppState();
}

class _SmartRetailAppState extends ConsumerState<SmartRetailApp> {
  late final AppLifecycleListener _lifecycleListener;

  @override
  void initState() {
    super.initState();
    // Refresh employee permissions whenever the app returns to the foreground
    // (throttled inside PermissionController to avoid unnecessary requests).
    _lifecycleListener = AppLifecycleListener(
      onResume: () {
        ref.read(permissionControllerProvider.notifier).refresh(force: false);
        ref.read(notificationControllerProvider.notifier).refresh(force: false);
      },
    );
  }

  @override
  void dispose() {
    _lifecycleListener.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final router = ref.watch(routerProvider);
    return MaterialApp.router(
      debugShowCheckedModeBanner: false,
      routerConfig: router,
      theme: AppTheme.light(),
      darkTheme: AppTheme.dark(),
      themeMode: ThemeMode.light,
      localizationsDelegates: const <LocalizationsDelegate<dynamic>>[
        AppLocalizations.delegate,
        // `material_ui` has its own MaterialLocalizations type, so the global
        // delegates must come from material_ui rather than the generated
        // `AppLocalizations.localizationsDelegates` (which uses
        // flutter_localizations' Material type).
        ...GlobalMaterialLocalizations.delegates,
      ],
      supportedLocales: AppLocalizations.supportedLocales,
      onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
    );
  }
}

# Smart Retail POS — Flutter Client

Android-first Flutter client for the Smart Retail Management backend (`backend/`).
The app is designed for Tanzanian retail shops: currency `TZS`, timezone
`Africa/Dar_es_Salaam`, and English / Swahili UI. It works offline — sales are
queued locally in Drift (SQLite) and synced when the server is reachable.

> **Status:** Foundation and all 15 Stitch screens implemented: splash,
> onboarding, sign in, change password, account states, owner dashboard,
> employee directory, add employee, permission management, POS checkout,
> product search, current sale, payment, receipt and sync status. Owner
> management screens for inventory, suppliers, purchase orders (create, receive,
> cancel), expenses and monthly reports are also wired to the live backend. Each
> screen uses the shared design tokens, theme, localization, API/auth stack and
> offline queue.

## Prerequisites

- Flutter **3.50+** / Dart **3.14+**
- Android SDK (for Android builds) and a running backend
  (`http://127.0.0.1:8000` on the host machine, API prefix `/api/v1`)

## Quick start

```powershell
cd mobile
flutter pub get
flutter gen-l10n
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1
```

`10.0.2.2` is the Android emulator's alias for the host loopback. On a physical
device use the host machine's LAN IP (for example
`http://192.168.1.20:8000/api/v1`), or connect over ADB and run
`adb reverse tcp:8000 tcp:8000` then use `http://127.0.0.1:8000/api/v1`.
The login screen also has **Server settings** to change and persist the API URL
on the device without rebuilding. Debug builds allow cleartext HTTP for local
development; release builds keep the platform default (use HTTPS).

For a physical device on Wi-Fi, start the backend on all interfaces
(`uvicorn app.main:app --host 0.0.0.0 --port 8000`) and allow inbound TCP 8000
through Windows Firewall.

### Barcode scanning

POS checkout and the current-sale screen open a full-screen camera scanner
(`mobile_scanner`) with flashlight, camera switching and a manual-entry fallback.
Android requests the `CAMERA` runtime permission; iOS declares
`NSCameraUsageDescription`. If camera access is denied or unavailable, the user
can still type the barcode on the same screen.

### Configuration (`--dart-define`)

| Define             | Default                           | Purpose                          |
| ------------------ | --------------------------------- | -------------------------------- |
| `API_BASE_URL`     | `http://10.0.2.2:8000/api/v1`     | Backend API base URL             |
| `APP_ENV`          | `development`                     | `production` enables prod checks |
| `DEFAULT_CURRENCY` | `TZS`                             | Display currency code            |
| `APP_TIMEZONE`     | `Africa/Dar_es_Salaam`            | Shop timezone                    |

## Project structure

```
lib/
├── main.dart                     # ProviderScope bootstrap
├── app/
│   ├── app.dart                  # MaterialApp.router (light/dark, en/sw)
│   ├── app_routes.dart           # Route constants for all 15 Stitch screens
│   └── router.dart               # GoRouter + auth/permission redirects
├── core/
│   ├── config/                   # AppConfig (dart-define values)
│   ├── database/                 # Drift AppDatabase (offline queue, cache)
│   ├── design/                   # Colour, typography, spacing, radius, theme
│   ├── network/                  # Dio API client, endpoints, error mapping
│   ├── storage/                  # Secure key/value store, device ID, queue repo
│   ├── sync/                     # Offline sale sync service
│   ├── utils/                    # Money/date formatters and validators
│   └── widgets/                  # Shared UI kit (button, field, card, chips…)
├── features/
│   ├── auth/
│   │   ├── application/          # Riverpod providers + AuthController
│   │   ├── data/                 # AuthRepository, session store, token refresh
│   │   └── domain/               # AppUser, AuthSession, roles, permissions
│   ├── owner/                    # Owner data models/repository + management screens
│   └── splash/presentation/      # Splash screen + session restore gate
└── l10n/
    ├── app_en.arb / app_sw.arb   # English and Swahili strings
    └── generated/                # flutter gen-l10n output (committed)
assets/fonts/                     # Bundled OFL fonts + licence texts
test/                             # Unit, controller, queue, sync and widget tests
```

## Foundation overview

### Design system

Tokens are extracted from the Stitch project `Smart Retail Flutter POS`:

- **Colours** — `lib/core/design/app_colors.dart` and `app_semantic_colors.dart`
  (primary `#0B2D5B`, secondary `#14B8A6`, accent orange `#F97316`, success,
  warning, error, full Material 3 light and dark `ColorScheme`s, plus an
  `AppSemanticColors` theme extension exposed via `context.semanticColors`).
- **Typography** — `app_typography.dart` (Red Hat Display for display/headlines,
  Instrument Sans for body/labels, Red Hat Mono for money/receipts). Fonts are
  bundled in `assets/fonts/` so the POS works offline; licences are in
  `assets/fonts/licenses/`.
- **Spacing & radii** — `app_spacing.dart` (4/8/12/16/24, 16dp page margin;
  radii 6/8/12/16/20).
- **Theme** — `app_theme.dart` builds `AppTheme.light()` and `AppTheme.dark()`
  with component themes for buttons, inputs, cards, chips, dialogs, sheets and
  snackbars.

### Localization

`l10n.yaml` generates `AppLocalizations` into `lib/l10n/generated/` from
`lib/l10n/app_en.arb` and `app_sw.arb`. Add every new string to **both** files
and run:

```powershell
flutter gen-l10n
```

> **Important:** the app is built on `material_ui`, which has its own
> `MaterialLocalizations` type. Use
> `AppLocalizations.delegate` + `GlobalMaterialLocalizations.delegates` from
> `material_ui` (as in `app.dart`) instead of the generated
> `AppLocalizations.localizationsDelegates` list, which points at
> `flutter_localizations`' Material type and breaks Swahili Material strings.

### Networking & error handling

- `ApiEndpoints` mirrors the backend modules (`/auth/*`, `/me`, `/employees`,
  `/products`, `/sales`, `/sync/sales`, `/reports/monthly`, `/scheduler/*`, …).
- `DioApiClient` attaches a UUID `X-Correlation-ID` and bearer token, performs
  single-flight refresh + one retry on expired-token `401`s, and calls
  `onUnauthorized` to clear the session when refresh fails. Business `401`s
  (`PASSWORD_CHANGE_REQUIRED`, `TEMPORARY_PASSWORD_EXPIRED`, `REAUTH_REQUIRED`)
  are surfaced without dropping the session.
- `ApiException.fromDioException` parses the backend envelope
  `{"error": {code, message, correlation_id, details}}` into stable error codes
  and maps transport failures (timeout, offline, cancelled, TLS) to friendly
  errors.

### Authentication

- `AppUser`, `UserRole`, `PermissionCode` mirror the identity module contract
  (`permissions` list with owner override in `hasPermission`).
- `AuthSessionStore` persists the session (`access_token`, rotating
  `refresh_token`, `user`) in `flutter_secure_storage`; other non-secret flags
  and the device ID use the same key/value abstraction.
- `AuthController` (`AsyncNotifier<AuthSession?>`) restores the cached session
  offline, then exposes `login`, `changePassword`, `refreshProfile`,
  `reauthenticate` and `logout` (local sign-out always succeeds).
- `TokenRefreshService` rotates refresh tokens using a bare Dio client and
  collapses concurrent refreshes into one request.

### Offline database & sync

- `AppDatabase` (Drift, schema v1) contains `PendingSales`, `CachedProducts`
  and `AppSettings`.
- `OfflineQueueRepository` enqueues sales by `client_transaction_id`, tracks
  attempts/errors, and moves sales between `pending`, `synced`, `conflict` and
  `failed`.
- `SyncService` drains pending sales through `POST /api/v1/sync/sales`,
  recording server conflicts (`status: conflict`) and mapping
  `SYNC_CONFLICT`/`409` errors into the conflict queue while leaving network
  failures pending for retry. Calls are single-flight per app instance.
- `connectivity_plus` exposes `networkStatusProvider` so screens can show
  offline banners and trigger `SyncService` when the connection returns.

### Routing & guards

`routerProvider` redirects based on auth state:

1. Restoring the session → `/` (`SplashScreen`), held for at least
   `AppDurations.splashHold` (0.9 s) on cold start so the brand screen never
   flashes past
2. Signed out → `/login` (or `/onboarding`); protected routes redirect to login
3. `must_change_password` → `/change-password`
4. Otherwise owners land on `/owner` (dashboard) and employees on `/pos`
   (checkout). Authenticated users are kept away from splash/onboarding/login.

| Stitch screen            | Route                     | Status      |
| ------------------------ | ------------------------- | ----------- |
| Splash Screen            | `/`                       | implemented |
| Onboarding               | `/onboarding`             | implemented |
| Sign In                  | `/login`                  | implemented |
| Change Password          | `/change-password`        | implemented |
| Account States           | `/account-states`         | implemented |
| Owner Dashboard          | `/owner`                  | implemented |
| Employee Directory       | `/owner/employees`        | implemented |
| Add Employee             | `/owner/employees/add`    | implemented |
| Permission Management    | `/owner/permissions`      | implemented |
| Owner Management Hub     | `/owner/more`             | implemented |
| Inventory                | `/owner/inventory`        | implemented |
| Suppliers                | `/owner/suppliers`        | implemented |
| Purchase Orders          | `/owner/purchases`        | implemented |
| New Purchase Order       | `/owner/purchases/new`    | implemented |
| Purchase Order Detail    | `/owner/purchases/:id`    | implemented |
| Expenses                 | `/owner/expenses`         | implemented |
| Monthly Reports          | `/owner/reports`          | implemented |
| Monthly Report Detail    | `/owner/reports/:id`      | implemented |
| POS Checkout             | `/pos`                    | implemented |
| Product Search           | `/pos/search`             | implemented |
| Current Sale             | `/pos/cart`               | implemented |
| Payment Confirmation     | `/pos/payment`            | implemented |
| Receipt                  | `/pos/receipt`            | implemented |
| Sync Status              | `/pos/sync`               | implemented |

### Shared widgets

`AppButton` (primary/secondary/text/danger, loading state, 48dp targets),
`AppTextField` (48dp, icons, localized password toggle), `BrandMark` (painted
storefront/cart logo), `AppLogo`, `AppCard`, `StatusChip`
(neutral/info/success/warning/error tones), `AppLoadingView`, `AppErrorView`
and `AppEmptyView`.

## Code generation

```powershell
flutter gen-l10n
dart run build_runner build --force-jit
```

`--force-jit` avoids the AOT `gen_snapshot.exe` step, which some Windows
machines with Smart App Control block. Generated files (`lib/l10n/generated/`,
`lib/core/database/app_database.g.dart`) are committed.

## Lint, format & tests

```powershell
cd mobile
flutter analyze
dart format --output=none --set-exit-if-changed lib test
flutter test
```

The test suite covers config, formatters/validators, design tokens, en/sw
localization, API error mapping and interceptors, token refresh, auth models /
session store / controller, Drift offline queue, sync service, shared widgets,
the splash screen and app boot + route guards.

> **Windows note:** if `flutter test` fails with *"An Application Control
> policy has blocked this file"* for `flutter_tester.exe`, Smart App Control is
> blocking the Flutter test engine. Run the tests in Linux (CI) or via Docker:
>
> ```powershell
> docker run --rm -v "${PWD}:/src:ro" -w /tmp ghcr.io/cirruslabs/flutter:stable `
>   bash -lc "cp -r /src /work && cd /work && rm -rf build .dart_tool && flutter pub get && flutter test"
> ```
>
> **Verified:** `flutter analyze` reports no issues, `dart format` is clean,
> all 125 tests pass on Linux with Flutter 3.50.0, and
> `flutter build apk --debug` produces
> `build/app/outputs/flutter-apk/app-debug.apk`.

## Implementing a Stitch screen

1. Open the matching reference in `screens/<name>/` at the repository root.
2. Register the screen widget for its route in `lib/app/router.dart`
   (keep the `AppRoutes` path constants).
3. Use `Theme.of(context)`, `context.semanticColors`, `AppSpacing` / `AppRadius`
   and the shared widgets instead of hard-coded values.
4. Put data access in the feature's `data/` repository using `ApiClient`, and
   state in Riverpod providers (`AsyncNotifier` / `Notifier`). Queue offline
   mutations through `OfflineQueueRepository`.
5. Add English and Swahili strings to both ARB files and run `flutter gen-l10n`.
6. Add widget/unit tests for the new screen and run the checks above.

## Android configuration

- `android/app/src/main/AndroidManifest.xml` sets the app label
  **Smart Retail POS** and the `INTERNET` permission.
- `android/app/src/debug/AndroidManifest.xml` enables
  `android:usesCleartextTraffic="true"` for talking to the local backend over
  HTTP in debug builds only.

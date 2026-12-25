import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../application/auth_providers.dart';
import '../application/permission_providers.dart';
import '../../employee/presentation/employee_navigation.dart';

class SignInScreen extends ConsumerStatefulWidget {
  const SignInScreen({super.key});

  @override
  _SignInScreenState createState() => _SignInScreenState();
}

class _SignInScreenState extends ConsumerState<SignInScreen> {
  final _formKey = GlobalKey<FormState>();
  final _identifier = TextEditingController();
  final _password = TextEditingController();
  bool _loading = false;

  @override
  void dispose() {
    _identifier.dispose();
    _password.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      backgroundColor: scheme.surfaceContainerLowest,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 390),
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.pageMargin),
              child: LayoutBuilder(
                builder: (context, constraints) => SingleChildScrollView(
                  child: ConstrainedBox(
                    constraints: BoxConstraints(
                      minHeight:
                          constraints.maxHeight - AppSpacing.pageMargin * 2,
                    ),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const SizedBox(height: AppSpacing.xl),
                        Form(
                          key: _formKey,
                          child: Column(
                            children: [
                              Container(
                                width: 64,
                                height: 64,
                                decoration: BoxDecoration(
                                  color: scheme.surfaceContainerLow,
                                  borderRadius: BorderRadius.circular(
                                    AppRadius.md,
                                  ),
                                ),
                                child: Icon(
                                  Symbols.shopping_cart,
                                  size: 34,
                                  color: scheme.primary,
                                  fill: 1,
                                ),
                              ),
                              const SizedBox(height: AppSpacing.md),
                              Text(
                                'Smart Retail Management',
                                textAlign: TextAlign.center,
                                style: AppTypography.headlineLarge.copyWith(
                                  color: scheme.primary,
                                ),
                              ),
                              const SizedBox(height: AppSpacing.xs),
                              Text(
                                'Welcome Back!',
                                style: AppTypography.titleMedium.copyWith(
                                  color: scheme.onSurface,
                                ),
                              ),
                              const SizedBox(height: AppSpacing.xs),
                              Text(
                                'Owners and employees sign in here',
                                style: AppTypography.bodyMedium.copyWith(
                                  color: scheme.onSurfaceVariant,
                                ),
                              ),
                              const SizedBox(height: AppSpacing.section),
                              AppTextField(
                                prefixIcon: Symbols.person,
                                controller: _identifier,
                                hintText: 'Username, Email or Phone',
                                textInputAction: TextInputAction.next,
                                validator: (value) =>
                                    value == null || value.trim().isEmpty
                                        ? 'Enter your username, email or phone'
                                        : null,
                              ),
                              const SizedBox(height: AppSpacing.md),
                              AppTextField(
                                prefixIcon: Symbols.lock,
                                controller: _password,
                                hintText: 'Password',
                                obscureText: true,
                                textInputAction: TextInputAction.done,
                                validator: (value) =>
                                    value == null || value.isEmpty
                                        ? 'Enter your password'
                                        : null,
                                onFieldSubmitted: (_) => _signIn(),
                              ),
                              const SizedBox(height: AppSpacing.md),
                              AppButton(
                                label: _loading ? 'Signing in...' : 'Login',
                                onPressed: _loading ? null : _signIn,
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: AppSpacing.xl),
                        Text(
                          'Version 2.2.0',
                          style: AppTypography.labelSmall.copyWith(
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _signIn() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _loading = true);
    try {
      await ref
          .read(authControllerProvider.notifier)
          .login(identifier: _identifier.text, password: _password.text);
      if (!mounted) return;
      final session = ref.read(authControllerProvider).value;
      if (session == null) return;
      if (session.mustChangePassword) {
        context.go(AppRoutes.changePassword);
      } else if (session.user.isOwner) {
        context.go(AppRoutes.ownerDashboard);
      } else {
        final permissions = ref.read(permissionControllerProvider);
        context.go(firstAllowedEmployeeRoute(permissions));
      }
    } catch (error) {
      if (!mounted) return;
      final message = error is ApiException
          ? error.message
          : 'Sign-in failed. Check your details and try again.';
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(message),
        ),
      );
      if (error is ApiException &&
          (error.temporaryPasswordExpired ||
              error.code == ApiErrorCode.accountDisabled)) {
        context.go(AppRoutes.accountStates);
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }
}
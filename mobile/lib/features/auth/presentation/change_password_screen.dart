import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_colors.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../application/auth_providers.dart';

import 'package:flutter_riverpod/flutter_riverpod.dart';

class ChangePasswordScreen extends ConsumerStatefulWidget {
  const ChangePasswordScreen({super.key});

  @override
  ConsumerState<ChangePasswordScreen> createState() =>
      _ChangePasswordScreenState();
}

class _ChangePasswordScreenState extends ConsumerState<ChangePasswordScreen> {
  final _formKey = GlobalKey<FormState>();
  final _password = TextEditingController();
  final _confirmation = TextEditingController();
  final _currentPassword = TextEditingController();
  bool _loading = false;

  bool get _hasLength => _password.text.length >= 8;
  bool get _hasNumber => _password.text.contains(RegExp('[0-9]'));
  bool get _hasLetter => _password.text.contains(RegExp('[A-Za-z]'));

  @override
  void dispose() {
    _password.dispose();
    _confirmation.dispose();
    _currentPassword.dispose();
    super.dispose();
  }

  Future<void> _updatePassword() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _loading = true);
    try {
      await ref
          .read(authControllerProvider.notifier)
          .changePassword(
            currentPassword: _currentPassword.text,
            newPassword: _password.text,
          );
      if (!mounted) return;
      final session = ref.read(authControllerProvider).value;
      if (session?.user.isOwner ?? false) {
        context.go(AppRoutes.ownerDashboard);
      } else {
        context.go(AppRoutes.posCheckout);
      }
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(error.toString())));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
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
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: IconButton(
                      tooltip: 'Back to login',
                      onPressed: () => context.go(AppRoutes.login),
                      icon: const Icon(Symbols.arrow_back),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),
                  Text(
                    'Change Your Password',
                    style: AppTypography.headlineLarge.copyWith(
                      color: scheme.onSurface,
                    ),
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    'Your account uses a temporary password. Please set a new one.',
                    style: AppTypography.bodyMedium.copyWith(
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: AppSpacing.section),
                  Form(
                    key: _formKey,
                    child: Column(
                      children: [
                        AppTextField(
                          controller: _currentPassword,
                          prefixIcon: Symbols.lock,
                          hintText: 'Current / Temporary Password',
                          obscureText: true,
                          validator: (value) => value == null || value.isEmpty
                              ? 'Enter your current password'
                              : null,
                        ),
                        const SizedBox(height: AppSpacing.md),
                        AppTextField(
                          controller: _password,
                          prefixIcon: Symbols.lock,
                          hintText: 'New Password',
                          obscureText: true,
                          textInputAction: TextInputAction.next,
                          onChanged: (_) => setState(() {}),
                          validator: (value) {
                            if (value == null || value.length < 8) {
                              return 'Use at least 8 characters';
                            }
                            if (!value.contains(RegExp('[0-9]')) ||
                                !value.contains(RegExp('[A-Za-z]'))) {
                              return 'Include a letter and a number';
                            }
                            return null;
                          },
                        ),
                        const SizedBox(height: AppSpacing.md),
                        AppTextField(
                          controller: _confirmation,
                          prefixIcon: Symbols.lock,
                          hintText: 'Confirm Password',
                          obscureText: true,
                          textInputAction: TextInputAction.done,
                          validator: (value) => value != _password.text
                              ? 'Passwords do not match'
                              : null,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),
                  _RequirementRow(
                    label: 'At least 8 characters',
                    met: _hasLength,
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  _RequirementRow(label: 'Include a number', met: _hasNumber),
                  const SizedBox(height: AppSpacing.sm),
                  _RequirementRow(label: 'Include a letter', met: _hasLetter),
                  const SizedBox(height: AppSpacing.section),
                  AppButton(
                    label: _loading ? 'Updating...' : 'Update Password',
                    onPressed: _loading ? null : _updatePassword,
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _RequirementRow extends StatelessWidget {
  const _RequirementRow({required this.label, required this.met});

  final String label;
  final bool met;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Row(
      children: [
        Icon(
          met ? Symbols.check_circle : Symbols.circle,
          size: 20,
          fill: met ? 1 : 0,
          color: met ? AppColors.success : scheme.onSurfaceVariant,
        ),
        const SizedBox(width: AppSpacing.sm),
        Text(
          label,
          style: AppTypography.bodyMedium.copyWith(color: scheme.onSurface),
        ),
      ],
    );
  }
}

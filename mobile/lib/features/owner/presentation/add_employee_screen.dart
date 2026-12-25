import 'package:go_router/go_router.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_colors.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import 'owner_navigation.dart';
import '../data/owner_repository.dart';

class AddEmployeeScreen extends ConsumerStatefulWidget {
  const AddEmployeeScreen({super.key});

  @override
  ConsumerState<AddEmployeeScreen> createState() => _AddEmployeeScreenState();
}

class _AddEmployeeScreenState extends ConsumerState<AddEmployeeScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameController = TextEditingController();
  final _phoneController = TextEditingController();
  final _emailController = TextEditingController();
  final _usernameController = TextEditingController();
  bool _active = true;
  bool _created = false;
  bool _loading = false;
  String _temporaryPassword = '';
  String _deliveryNote = '';

  @override
  void dispose() {
    _nameController.dispose();
    _phoneController.dispose();
    _emailController.dispose();
    _usernameController.dispose();
    super.dispose();
  }

  Future<void> _createEmployee() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _loading = true);
    try {
      final result = await ref
          .read(ownerRepositoryProvider)
          .createEmployee(
            fullName: _nameController.text,
            phone: _phoneController.text,
            email: _emailController.text,
            username: _usernameController.text,
            permissions: const [
              'view_products',
              'view_inventory',
              'process_pos_sales',
            ],
          );
      if (!mounted) return;
      setState(() {
        _temporaryPassword =
            result['temporary_password']?.toString() ?? 'Generated securely';
        _deliveryNote = _credentialsDeliveryNote(result);
        _created = true;
      });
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
      backgroundColor: scheme.surface,
      appBar: const OwnerPageHeader(
        title: 'Add Employee',
        backRoute: AppRoutes.employeeDirectory,
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: ListView(
            padding: const EdgeInsets.all(AppSpacing.pageMargin),
            children: [
              Center(
                child: Container(
                  width: 80,
                  height: 80,
                  decoration: BoxDecoration(
                    color: scheme.surfaceContainer,
                    shape: BoxShape.circle,
                  ),
                  child: Icon(
                    Symbols.photo_camera,
                    size: 32,
                    color: scheme.onSurfaceVariant,
                  ),
                ),
              ),
              const SizedBox(height: AppSpacing.lg),
              if (!_created) ...[
                Form(
                  key: _formKey,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _LabeledField(
                        label: 'Full Name *',
                        child: AppTextField(
                          controller: _nameController,
                          hintText: 'Enter full name',
                          textCapitalization: TextCapitalization.words,
                          validator: (value) =>
                              value == null || value.trim().isEmpty
                              ? 'Enter the employee’s full name'
                              : null,
                        ),
                      ),
                      const SizedBox(height: AppSpacing.md),
                      _LabeledField(
                        label: 'Phone Number',
                        child: AppTextField(
                          controller: _phoneController,
                          hintText: 'Enter phone (optional)',
                          keyboardType: TextInputType.phone,
                        ),
                      ),
                      const SizedBox(height: AppSpacing.md),
                      _LabeledField(
                        label: 'Email',
                        child: AppTextField(
                          controller: _emailController,
                          hintText: 'Enter email for login details (optional)',
                          keyboardType: TextInputType.emailAddress,
                          textCapitalization: TextCapitalization.none,
                        ),
                      ),
                      const SizedBox(height: AppSpacing.md),
                      _LabeledField(
                        label: 'Username *',
                        child: AppTextField(
                          controller: _usernameController,
                          hintText: 'Choose username',
                          textCapitalization: TextCapitalization.none,
                          validator: (value) =>
                              value == null || value.trim().isEmpty
                              ? 'Choose a username'
                              : null,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.md),
                Card(
                  child: InkWell(
                    borderRadius: BorderRadius.circular(AppRadius.lg),
                    onTap: () => context.go(AppRoutes.permissionManagement),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: AppSpacing.md,
                        vertical: AppSpacing.md,
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              'Select permissions',
                              style: AppTypography.bodyLarge.copyWith(
                                color: scheme.onSurface,
                              ),
                            ),
                          ),
                          Icon(
                            Symbols.chevron_right,
                            color: scheme.onSurfaceVariant,
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: AppSpacing.md),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(
                    'Account Status',
                    style: AppTypography.labelMedium,
                  ),
                  subtitle: Text(
                    _active ? 'Active' : 'Inactive',
                    style: AppTypography.bodyMedium.copyWith(
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                  value: _active,
                  onChanged: (value) => setState(() => _active = value),
                ),
                const SizedBox(height: AppSpacing.md),
                AppButton(
                  label: _loading ? 'Creating...' : 'Create Employee',
                  onPressed: _loading ? null : _createEmployee,
                ),
              ] else ...[
                Container(
                  padding: const EdgeInsets.all(AppSpacing.md),
                  decoration: BoxDecoration(
                    color: AppColors.warningContainer,
                    borderRadius: BorderRadius.circular(AppRadius.md),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Temporary Password (Shown Once)',
                        style: AppTypography.labelMedium.copyWith(
                          color: AppColors.onWarningContainer,
                        ),
                      ),
                      const SizedBox(height: AppSpacing.xs),
                      Text(
                        'Share securely with ${_nameController.text.trim()}. It will not be shown again on their profile.',
                        style: AppTypography.bodyMedium.copyWith(
                          color: AppColors.onWarningContainer,
                        ),
                      ),
                      if (_deliveryNote.isNotEmpty) ...[
                        const SizedBox(height: AppSpacing.sm),
                        Text(
                          'Username: ${_usernameController.text.trim()}. $_deliveryNote',
                          style: AppTypography.bodyMedium.copyWith(
                            color: AppColors.onWarningContainer,
                          ),
                        ),
                      ],
                      const SizedBox(height: AppSpacing.md),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(AppSpacing.sm),
                        decoration: BoxDecoration(
                          color: scheme.surfaceContainerLowest,
                          borderRadius: BorderRadius.circular(AppRadius.sm),
                        ),
                        child: Text(
                          _temporaryPassword,
                          textAlign: TextAlign.center,
                          style: AppTypography.monoMedium.copyWith(
                            color: scheme.onSurface,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.md),
                AppButton(
                  label: 'Done',
                  onPressed: () => context.go(AppRoutes.employeeDirectory),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

String _credentialsDeliveryNote(Map<String, dynamic> result) {
  final notification = result['credentials_notification'];
  if (notification is! Map) return '';
  final channel = notification['channel']?.toString();
  final recipient = notification['recipient_email']?.toString();
  final mode = notification['delivery_mode']?.toString();
  if (channel == 'email') {
    final target = recipient == null || recipient.isEmpty
        ? 'the employee'
        : recipient;
    return mode == 'smtp'
        ? 'Login details emailed to $target.'
        : 'Login details queued in the email outbox for $target. Configure SMTP to send external email.';
  }
  if (channel == 'in_app') {
    return 'No email on file: login details saved as an in-app notification.';
  }
  return '';
}

class _LabeledField extends StatelessWidget {
  const _LabeledField({required this.label, required this.child});

  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.xs),
          child: Text(
            label,
            style: AppTypography.labelMedium.copyWith(color: scheme.onSurface),
          ),
        ),
        child,
      ],
    );
  }
}

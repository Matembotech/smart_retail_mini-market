import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_routes.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';

class OnboardingScreen extends ConsumerStatefulWidget {
  const OnboardingScreen({super.key});

  @override
  ConsumerState<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends ConsumerState<OnboardingScreen> {
  static const _steps = <_OnboardingStep>[
    _OnboardingStep(
      title: 'Smarter Retail\nfor a Growing Business',
      subtitle:
          'Easily manage sales, inventory, and employees in your supermarket.',
    ),
    _OnboardingStep(
      title: 'Fast Checkout\nEven When Offline',
      subtitle:
          'Scan items, record TZS payments, and sync receipts automatically.',
    ),
    _OnboardingStep(
      title: 'Clear Control\nfor Shop Owners',
      subtitle:
          'Assign employee permissions, track daily sales, and spot low stock.',
    ),
  ];

  final PageController _pageController = PageController();
  int _currentStep = 0;

  @override
  void dispose() {
    _pageController.dispose();
    super.dispose();
  }

  void _openLogin() {
    context.go(AppRoutes.login);
  }

  void _continue() {
    if (_currentStep < _steps.length - 1) {
      _selectStep(_currentStep + 1);
      return;
    }
    _openLogin();
  }

  void _selectStep(int index) {
    _pageController.animateToPage(
      index,
      duration: AppDurations.surfaceEnter,
      curve: Curves.easeOutCubic,
    );
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final bottomInset = MediaQuery.paddingOf(context).bottom;

    return Scaffold(
      backgroundColor: scheme.surfaceContainerLowest,
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 390),
          child: ColoredBox(
            color: scheme.surfaceContainerLowest,
            child: Stack(
              fit: StackFit.expand,
              children: [
                SafeArea(
                  bottom: false,
                  child: Column(
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(
                          AppSpacing.pageMargin,
                          AppSpacing.lg,
                          AppSpacing.pageMargin,
                          0,
                        ),
                        child: Align(
                          alignment: AlignmentDirectional.centerEnd,
                          child: Semantics(
                            button: true,
                            label: 'Skip onboarding',
                            child: OutlinedButton(
                              onPressed: _openLogin,
                              style: OutlinedButton.styleFrom(
                                minimumSize: const Size(0, 32),
                                padding: const EdgeInsets.symmetric(
                                  horizontal: AppSpacing.md,
                                ),
                                visualDensity: VisualDensity.compact,
                                shape: const StadiumBorder(),
                              ),
                              child: const Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text('Skip'),
                                  SizedBox(width: AppSpacing.xs),
                                  Icon(Symbols.chevron_right, size: 18),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                      Expanded(
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(
                            AppSpacing.pageMargin,
                            AppSpacing.sm,
                            AppSpacing.pageMargin,
                            AppSpacing.section,
                          ),
                          child: Column(
                            children: [
                              _HeroIllustration(onError: null),
                              const SizedBox(height: AppSpacing.section),
                              Expanded(
                                child: Column(
                                  children: [
                                    Expanded(
                                      child: PageView.builder(
                                        controller: _pageController,
                                        itemCount: _steps.length,
                                        onPageChanged: (index) {
                                          setState(() => _currentStep = index);
                                        },
                                        itemBuilder: (context, index) {
                                          final step = _steps[index];
                                          return SingleChildScrollView(
                                            child: Column(
                                              mainAxisSize: MainAxisSize.min,
                                              children: [
                                                Text(
                                                  step.title,
                                                  textAlign: TextAlign.center,
                                                  style: AppTypography
                                                      .displayLargeMobile
                                                      .copyWith(
                                                        color: scheme.primary,
                                                      ),
                                                ),
                                                const SizedBox(
                                                  height: AppSpacing.sm,
                                                ),
                                                Text(
                                                  step.subtitle,
                                                  textAlign: TextAlign.center,
                                                  style: AppTypography
                                                      .bodyMedium
                                                      .copyWith(
                                                        color: scheme
                                                            .onSurfaceVariant,
                                                      ),
                                                ),
                                              ],
                                            ),
                                          );
                                        },
                                      ),
                                    ),
                                    const SizedBox(height: AppSpacing.sm),
                                    const _FeatureCards(),
                                  ],
                                ),
                              ),
                              const SizedBox(height: AppSpacing.md),
                              _Pagination(
                                currentStep: _currentStep,
                                onSelect: _selectStep,
                              ),
                              const SizedBox(height: AppSpacing.md),
                              FilledButton(
                                onPressed: _continue,
                                style: FilledButton.styleFrom(
                                  minimumSize: const Size.fromHeight(48),
                                  shape: const StadiumBorder(),
                                ),
                                child: const Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Text('Get Started'),
                                    SizedBox(width: AppSpacing.xs),
                                    Icon(Symbols.chevron_right, size: 20),
                                  ],
                                ),
                              ),
                              SizedBox(height: AppSpacing.lg + bottomInset),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                Positioned(
                  left: 0,
                  right: 0,
                  bottom: 0,
                  height: 40 + bottomInset,
                  child: IgnorePointer(
                    child: CustomPaint(
                      painter: _OnboardingWavePainter(
                        secondary: scheme.secondary,
                        tertiary: scheme.tertiary,
                        primary: scheme.primary,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _OnboardingStep {
  const _OnboardingStep({required this.title, required this.subtitle});

  final String title;
  final String subtitle;
}

class _HeroIllustration extends StatelessWidget {
  const _HeroIllustration({required this.onError});

  final ImageErrorWidgetBuilder? onError;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      height: 256,
      width: double.infinity,
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(AppRadius.xl),
        border: Border.all(color: scheme.outlineVariant.withValues(alpha: 0.6)),
      ),
      clipBehavior: Clip.antiAlias,
      child: Image.asset(
        'assets/images/onboarding_hero.jpg',
        fit: BoxFit.cover,
        filterQuality: FilterQuality.medium,
        errorBuilder:
            onError ??
            (context, error, stackTrace) => Center(
              child: Icon(Symbols.storefront, size: 96, color: scheme.primary),
            ),
      ),
    );
  }
}

class _FeatureCards extends StatelessWidget {
  const _FeatureCards();

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Row(
      children: [
        Expanded(
          child: _FeatureCard(
            icon: Symbols.shopping_cart,
            label: 'Fast\nSales',
            scheme: scheme,
          ),
        ),
        const SizedBox(width: AppSpacing.sm),
        Expanded(
          child: _FeatureCard(
            icon: Symbols.inventory_2,
            label: 'Real-time\nInventory',
            scheme: scheme,
          ),
        ),
        const SizedBox(width: AppSpacing.sm),
        Expanded(
          child: _FeatureCard(
            icon: Symbols.trending_up,
            label: 'Powerful\nReports',
            scheme: scheme,
          ),
        ),
      ],
    );
  }
}

class _FeatureCard extends StatelessWidget {
  const _FeatureCard({
    required this.icon,
    required this.label,
    required this.scheme,
  });

  final IconData icon;
  final String label;
  final ColorScheme scheme;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 112,
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.sm,
        vertical: AppSpacing.md,
      ),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(AppRadius.lg),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: scheme.primary,
              shape: BoxShape.circle,
            ),
            child: Icon(icon, size: 20, fill: 1, color: scheme.onPrimary),
          ),
          const SizedBox(height: AppSpacing.sm),
          Text(
            label,
            textAlign: TextAlign.center,
            style: AppTypography.labelMedium.copyWith(color: scheme.primary),
          ),
        ],
      ),
    );
  }
}

class _Pagination extends StatelessWidget {
  const _Pagination({required this.currentStep, required this.onSelect});

  final int currentStep;
  final ValueChanged<int> onSelect;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Semantics(
      label: 'Onboarding step ${currentStep + 1} of 3',
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: List.generate(3, (index) {
          final selected = index == currentStep;
          return Padding(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs),
            child: Semantics(
              button: true,
              selected: selected,
              label: 'Step ${index + 1}',
              child: InkWell(
                onTap: () => onSelect(index),
                borderRadius: BorderRadius.circular(AppRadius.full),
                child: AnimatedContainer(
                  duration: AppDurations.stateChange,
                  width: 10,
                  height: 10,
                  decoration: BoxDecoration(
                    color: selected ? scheme.primary : scheme.outlineVariant,
                    shape: BoxShape.circle,
                  ),
                ),
              ),
            ),
          );
        }),
      ),
    );
  }
}

class _OnboardingWavePainter extends CustomPainter {
  const _OnboardingWavePainter({
    required this.secondary,
    required this.tertiary,
    required this.primary,
  });

  final Color secondary;
  final Color tertiary;
  final Color primary;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    canvas.save();
    canvas.scale(size.width / 390, size.height / 40);

    final paint = Paint()..isAntiAlias = true;
    paint.color = secondary;
    canvas.drawPath(
      Path()
        ..moveTo(0, 12)
        ..cubicTo(85, 26, 165, 34, 250, 32)
        ..lineTo(0, 40)
        ..close(),
      paint,
    );
    paint.color = tertiary;
    canvas.drawPath(
      Path()
        ..moveTo(390, 4)
        ..cubicTo(330, 22, 260, 32, 190, 34)
        ..lineTo(390, 40)
        ..close(),
      paint,
    );
    paint.color = primary;
    canvas.drawPath(
      Path()
        ..moveTo(0, 30)
        ..cubicTo(120, 20, 270, 36, 390, 24)
        ..lineTo(390, 40)
        ..lineTo(0, 40)
        ..close(),
      paint,
    );
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _OnboardingWavePainter oldDelegate) {
    return oldDelegate.secondary != secondary ||
        oldDelegate.tertiary != tertiary ||
        oldDelegate.primary != primary;
  }
}

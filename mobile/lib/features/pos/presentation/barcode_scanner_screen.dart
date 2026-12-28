import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../../../core/design/app_colors.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';

/// Opens the continuous camera barcode scanner and returns every scanned (or
/// manually entered) barcode in scan order, or `null` when the user closes the
/// scanner without adding anything to the cart.
Future<List<String>?> openBarcodeScanner(BuildContext context) {
  return Navigator.of(context).push<List<String>>(
    MaterialPageRoute<List<String>>(
      builder: (_) => const BarcodeScannerScreen(),
    ),
  );
}

/// Full-screen barcode scanner used by the POS checkout flow.
///
/// The camera keeps scanning automatically while the user scans several
/// products. Each detection is accumulated in a local list (duplicate camera
/// detections within a short cooldown are ignored) and only returned to the
/// cart when the user taps "Add ... to cart". When the camera is unavailable
/// or permission is denied, barcodes can still be added manually.
class BarcodeScannerScreen extends StatefulWidget {
  const BarcodeScannerScreen({super.key, this.scannerBuilder});

  /// Optional replacement for the camera preview, used by widget tests to
  /// simulate barcode detections without a camera plugin.
  final Widget Function(BuildContext context, ValueChanged<String> onDetected)?
  scannerBuilder;

  @override
  State<BarcodeScannerScreen> createState() => _BarcodeScannerScreenState();
}

class _BarcodeScannerScreenState extends State<BarcodeScannerScreen>
    with WidgetsBindingObserver {
  /// A barcode must leave the camera view for at least this long before the
  /// same value is treated as a new scan. Continuous camera frames arrive
  /// roughly every 250 ms, so holding a product steady will never add it twice.
  static const Duration _rearmDelay = Duration(milliseconds: 800);

  MobileScannerController? _controller;
  StreamSubscription<BarcodeCapture>? _barcodeSubscription;
  final List<String> _barcodes = <String>[];
  final Map<String, DateTime> _lastSeenAt = <String, DateTime>{};
  final Set<String> _addedInCurrentView = <String>{};
  String? _lastAddedCode;
  bool _isPausedForDialog = false;

  @override
  void initState() {
    super.initState();
    if (widget.scannerBuilder == null) {
      final controller = MobileScannerController(
        autoStart: false,
        // `normal` keeps the analyzer responsive between separate scans.
        // Re-scanning the same product is handled below: a barcode is added
        // again only after it has left the camera view for a short re-arm
        // delay, so holding a product steady never adds duplicates.
        detectionSpeed: DetectionSpeed.normal,
        autoZoom: true,
      );
      _controller = controller;
      _barcodeSubscription = controller.barcodes.listen(
        _onDetect,
        onError: (Object _) {
          // Camera/detection errors are surfaced through the controller state.
        },
      );
      WidgetsBinding.instance.addObserver(this);
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) unawaited(_startCamera());
      });
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final controller = _controller;
    if (controller == null || !controller.value.hasCameraPermission) return;
    switch (state) {
      case AppLifecycleState.resumed:
        if (!_isPausedForDialog) unawaited(_startCamera());
      case AppLifecycleState.inactive:
        unawaited(_pauseCamera());
      case AppLifecycleState.detached:
      case AppLifecycleState.hidden:
      case AppLifecycleState.paused:
        return;
    }
  }

  @override
  void dispose() {
    if (_controller != null) {
      WidgetsBinding.instance.removeObserver(this);
      unawaited(_barcodeSubscription?.cancel());
      _barcodeSubscription = null;
      unawaited(_controller!.dispose());
    }
    super.dispose();
  }

  Future<void> _startCamera() async {
    final controller = _controller;
    if (controller == null) return;
    if (controller.value.isRunning || controller.value.isStarting) return;
    try {
      await controller.start();
    } on MobileScannerException {
      // The preview surfaces camera/plugin errors and keeps manual entry usable.
    }
  }

  Future<void> _pauseCamera() async {
    try {
      await _controller?.pause();
    } on MobileScannerException {
      // Ignore pause failures while the controller is initializing.
    }
  }

  Future<void> _toggleTorch() async {
    try {
      await _controller?.toggleTorch();
    } on MobileScannerException {
      // Torch support is optional and varies by device.
    }
  }

  Future<void> _switchCamera() async {
    try {
      await _controller?.switchCamera();
    } on MobileScannerException {
      // Switching cameras is optional and varies by device.
    }
  }

  void _onDetect(BarcodeCapture capture) {
    for (final barcode in capture.barcodes) {
      final value = barcode.rawValue?.trim();
      if (value != null && value.isNotEmpty) {
        _addBarcode(value, fromCamera: true);
        return;
      }
    }
  }

  void _addBarcode(String rawValue, {bool fromCamera = false}) {
    final code = rawValue.trim();
    if (code.isEmpty || !mounted) return;
    final now = DateTime.now();
    if (fromCamera) {
      final previousSeen = _lastSeenAt[code];
      _lastSeenAt[code] = now;
      final isNewPresentation =
          previousSeen == null || now.difference(previousSeen) >= _rearmDelay;
      if (!isNewPresentation && _addedInCurrentView.contains(code)) return;
      if (isNewPresentation) _addedInCurrentView.remove(code);
      _addedInCurrentView.add(code);
    } else {
      // Keep the live camera from immediately re-adding a manually entered
      // barcode that happens to be in front of the lens.
      _lastSeenAt[code] = now;
      _addedInCurrentView.add(code);
    }
    setState(() {
      _barcodes.add(code);
      _lastAddedCode = code;
    });
    unawaited(HapticFeedback.selectionClick());
  }

  void _removeOne(String code) {
    final index = _barcodes.lastIndexOf(code);
    if (index < 0) return;
    setState(() => _barcodes.removeAt(index));
  }

  void _clearScanned() {
    setState(() {
      _barcodes.clear();
      _lastAddedCode = null;
    });
  }

  void _finish() {
    if (_barcodes.isEmpty) return;
    final result = List<String>.unmodifiable(_barcodes);
    unawaited(_pauseCamera());
    Navigator.of(context).pop(result);
  }

  Future<void> _enterManually() async {
    _isPausedForDialog = true;
    await _pauseCamera();
    if (!mounted) return;
    final barcode = await showDialog<String>(
      context: context,
      builder: (_) => const _ManualBarcodeDialog(),
    );
    if (!mounted) return;
    if (barcode != null && barcode.trim().isNotEmpty) {
      // Manual input is explicit, so it bypasses the camera cooldown but still
      // updates it to prevent the live camera re-detecting the same code.
      _addBarcode(barcode);
    }
    _isPausedForDialog = false;
    unawaited(_startCamera());
  }

  Rect _scanFrame(BoxConstraints constraints) {
    final width = (constraints.maxWidth - 64).clamp(180.0, 320.0).toDouble();
    const height = 170.0;
    return Rect.fromCenter(
      center: Offset(constraints.maxWidth / 2, constraints.maxHeight * 0.32),
      width: width,
      height: height,
    );
  }

  String _cameraErrorMessage(MobileScannerException error) {
    return switch (error.errorCode) {
      MobileScannerErrorCode.permissionDenied =>
        'Camera permission is required to scan barcodes. Allow camera access '
            'in Settings, or enter the barcode manually.',
      MobileScannerErrorCode.unsupported =>
        'Camera scanning is not supported on this device. Enter the barcode '
            'manually.',
      _ => 'Could not start the camera. Enter the barcode manually.',
    };
  }

  Widget _cameraUnavailable(MobileScannerException error) {
    return ColoredBox(
      color: Colors.black,
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(AppSpacing.xl),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Symbols.photo_camera, size: 56, color: Colors.white70),
              const SizedBox(height: AppSpacing.lg),
              Text(
                'Camera unavailable',
                textAlign: TextAlign.center,
                style: AppTypography.titleLarge.copyWith(color: Colors.white),
              ),
              const SizedBox(height: AppSpacing.sm),
              Text(
                _cameraErrorMessage(error),
                textAlign: TextAlign.center,
                style: AppTypography.bodyMedium.copyWith(color: Colors.white70),
              ),
              const SizedBox(height: AppSpacing.xl),
              FilledButton.icon(
                onPressed: _enterManually,
                icon: const Icon(Symbols.keyboard),
                label: const Text('Enter barcode manually'),
              ),
              const SizedBox(height: AppSpacing.sm),
              TextButton(
                onPressed: () => unawaited(_startCamera()),
                child: const Text('Try camera again'),
              ),
            ],
          ),
        ),
      ),
    );
  }

  String get _addButtonLabel {
    final count = _barcodes.length;
    return count == 1 ? 'Add 1 item to cart' : 'Add $count items to cart';
  }

  List<({String code, int quantity})> _groupedBarcodes() {
    final counts = <String, int>{};
    final order = <String>[];
    for (final code in _barcodes) {
      if (!counts.containsKey(code)) order.add(code);
      counts[code] = (counts[code] ?? 0) + 1;
    }
    return [for (final code in order) (code: code, quantity: counts[code]!)];
  }

  Widget _buildScannedPanel(BuildContext context, BoxConstraints constraints) {
    final scheme = Theme.of(context).colorScheme;
    final grouped = _groupedBarcodes();
    return Positioned(
      left: AppSpacing.lg,
      right: AppSpacing.lg,
      bottom: AppSpacing.md,
      child: SafeArea(
        top: false,
        child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: constraints.maxHeight * 0.46),
          child: Container(
            padding: const EdgeInsets.all(AppSpacing.md),
            decoration: BoxDecoration(
              color: Colors.black.withValues(alpha: 0.78),
              borderRadius: BorderRadius.circular(AppRadius.lg),
              border: Border.all(color: Colors.white24),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    const Icon(
                      Symbols.shopping_basket,
                      size: 18,
                      color: Colors.white,
                    ),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      child: Text(
                        _barcodes.isEmpty
                            ? 'Scanned items'
                            : 'Scanned items (${_barcodes.length})',
                        style: AppTypography.titleMedium.copyWith(
                          color: Colors.white,
                        ),
                      ),
                    ),
                    if (_barcodes.isNotEmpty)
                      TextButton(
                        onPressed: _clearScanned,
                        style: TextButton.styleFrom(
                          foregroundColor: Colors.white70,
                          visualDensity: VisualDensity.compact,
                        ),
                        child: const Text('Clear'),
                      ),
                  ],
                ),
                if (grouped.isEmpty)
                  Padding(
                    padding: const EdgeInsets.symmetric(
                      vertical: AppSpacing.sm,
                    ),
                    child: Text(
                      'Scan a barcode to add it to this list',
                      textAlign: TextAlign.center,
                      style: AppTypography.labelMedium.copyWith(
                        color: Colors.white70,
                      ),
                    ),
                  )
                else
                  Flexible(
                    child: ListView.separated(
                      shrinkWrap: true,
                      padding: EdgeInsets.zero,
                      itemCount: grouped.length,
                      separatorBuilder: (_, _) =>
                          const Divider(height: 1, color: Colors.white12),
                      itemBuilder: (context, index) {
                        final entry = grouped[index];
                        return ListTile(
                          dense: true,
                          contentPadding: EdgeInsets.zero,
                          leading: const Icon(
                            Symbols.qr_code_2,
                            color: Colors.white70,
                            size: 20,
                          ),
                          title: Text(
                            entry.code,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: AppTypography.monoSmall.copyWith(
                              color: Colors.white,
                            ),
                          ),
                          trailing: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              if (entry.quantity > 1)
                                Container(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: AppSpacing.sm,
                                    vertical: 2,
                                  ),
                                  decoration: BoxDecoration(
                                    color: scheme.primary,
                                    borderRadius: BorderRadius.circular(
                                      AppRadius.full,
                                    ),
                                  ),
                                  child: Text(
                                    '×${entry.quantity}',
                                    style: AppTypography.labelSmall.copyWith(
                                      color: scheme.onPrimary,
                                    ),
                                  ),
                                ),
                              IconButton(
                                tooltip: 'Remove ${entry.code}',
                                visualDensity: VisualDensity.compact,
                                onPressed: () => _removeOne(entry.code),
                                icon: const Icon(
                                  Symbols.close,
                                  color: Colors.white70,
                                  size: 20,
                                ),
                              ),
                            ],
                          ),
                        );
                      },
                    ),
                  ),
                const SizedBox(height: AppSpacing.sm),
                OutlinedButton.icon(
                  onPressed: _enterManually,
                  style: OutlinedButton.styleFrom(
                    foregroundColor: Colors.white,
                    side: const BorderSide(color: Colors.white54),
                  ),
                  icon: const Icon(Symbols.keyboard),
                  label: const Text('Enter barcode manually'),
                ),
                const SizedBox(height: AppSpacing.sm),
                FilledButton.icon(
                  onPressed: _barcodes.isEmpty ? null : _finish,
                  icon: const Icon(Symbols.add_shopping_cart),
                  label: Text(_addButtonLabel),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildPreview(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final frame = _scanFrame(constraints);
        return Stack(
          fit: StackFit.expand,
          children: [
            if (widget.scannerBuilder != null)
              widget.scannerBuilder!(
                context,
                (value) => _addBarcode(value, fromCamera: true),
              )
            else
              MobileScanner(
                controller: _controller,
                // No scan window: the analyzer scans the full preview so a
                // barcode that is close to (or partly crosses) the visual frame
                // is still detected automatically.
                tapToFocus: true,
                errorBuilder: (_, error) => _cameraUnavailable(error),
              ),
            IgnorePointer(
              child: CustomPaint(painter: _ScanOverlayPainter(frame: frame)),
            ),
            Positioned(
              top: AppSpacing.lg,
              left: AppSpacing.xl,
              right: AppSpacing.xl,
              child: Center(
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.lg,
                    vertical: AppSpacing.sm,
                  ),
                  decoration: BoxDecoration(
                    color: Colors.black.withValues(alpha: 0.6),
                    borderRadius: BorderRadius.circular(AppRadius.full),
                  ),
                  child: Text(
                    _lastAddedCode == null
                        ? 'Align the barcode inside the frame'
                        : 'Added $_lastAddedCode · scan next item',
                    textAlign: TextAlign.center,
                    style: AppTypography.labelLarge.copyWith(
                      color: Colors.white,
                    ),
                  ),
                ),
              ),
            ),
            _buildScannedPanel(context, constraints),
          ],
        );
      },
    );
  }

  Widget _buildBody(BuildContext context) {
    final controller = _controller;
    if (controller == null) return _buildPreview(context);
    return ValueListenableBuilder<MobileScannerState>(
      valueListenable: controller,
      builder: (context, state, _) {
        final error = state.error;
        if (error != null) return _cameraUnavailable(error);
        return _buildPreview(context);
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final controller = _controller;
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        leading: IconButton(
          tooltip: 'Close scanner',
          onPressed: () => Navigator.of(context).pop(),
          icon: const Icon(Symbols.close),
        ),
        title: const Text('Scan Barcode'),
        actions: [
          if (controller != null)
            ValueListenableBuilder<MobileScannerState>(
              valueListenable: controller,
              builder: (context, state, _) {
                final torchOn = state.torchState == TorchState.on;
                final canToggle =
                    state.isInitialized &&
                    state.isRunning &&
                    state.torchState != TorchState.unavailable;
                return IconButton(
                  tooltip: torchOn
                      ? 'Turn flashlight off'
                      : 'Turn flashlight on',
                  onPressed: canToggle ? () => unawaited(_toggleTorch()) : null,
                  icon: Icon(torchOn ? Symbols.flash_on : Symbols.flash_off),
                );
              },
            ),
          if (controller != null)
            ValueListenableBuilder<MobileScannerState>(
              valueListenable: controller,
              builder: (context, state, _) {
                if ((state.availableCameras ?? 0) < 2) {
                  return const SizedBox.shrink();
                }
                return IconButton(
                  tooltip: 'Switch camera',
                  onPressed: () => unawaited(_switchCamera()),
                  icon: const Icon(Symbols.cameraswitch),
                );
              },
            ),
        ],
      ),
      body: _buildBody(context),
    );
  }
}

class _ScanOverlayPainter extends CustomPainter {
  const _ScanOverlayPainter({required this.frame});

  final Rect frame;

  @override
  void paint(Canvas canvas, Size size) {
    final radius = Radius.circular(AppRadius.lg);
    final frameRRect = RRect.fromRectAndRadius(frame, radius);

    final mask = Path()
      ..fillType = PathFillType.evenOdd
      ..addRect(Offset.zero & size)
      ..addRRect(frameRRect);
    canvas.drawPath(mask, Paint()..color = const Color(0x99000000));

    final outline = Paint()
      ..color = const Color(0xCCFFFFFF)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2;
    canvas.drawRRect(frameRRect, outline);

    final bracket = Paint()
      ..color = AppColors.lightSecondary
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    const length = 26.0;
    final r = frame;
    final corners = Path()
      ..moveTo(r.left, r.top + radius.y + length)
      ..lineTo(r.left, r.top + radius.y)
      ..quadraticBezierTo(r.left, r.top, r.left + radius.x, r.top)
      ..lineTo(r.left + radius.x + length, r.top)
      ..moveTo(r.right - radius.x - length, r.top)
      ..lineTo(r.right - radius.x, r.top)
      ..quadraticBezierTo(r.right, r.top, r.right, r.top + radius.y)
      ..lineTo(r.right, r.top + radius.y + length)
      ..moveTo(r.right, r.bottom - radius.y - length)
      ..lineTo(r.right, r.bottom - radius.y)
      ..quadraticBezierTo(r.right, r.bottom, r.right - radius.x, r.bottom)
      ..lineTo(r.right - radius.x - length, r.bottom)
      ..moveTo(r.left + radius.x + length, r.bottom)
      ..lineTo(r.left + radius.x, r.bottom)
      ..quadraticBezierTo(r.left, r.bottom, r.left, r.bottom - radius.y)
      ..lineTo(r.left, r.bottom - radius.y - length);
    canvas.drawPath(corners, bracket);
  }

  @override
  bool shouldRepaint(covariant _ScanOverlayPainter oldDelegate) =>
      oldDelegate.frame != frame;
}

class _ManualBarcodeDialog extends StatefulWidget {
  const _ManualBarcodeDialog();

  @override
  State<_ManualBarcodeDialog> createState() => _ManualBarcodeDialogState();
}

class _ManualBarcodeDialogState extends State<_ManualBarcodeDialog> {
  final TextEditingController _controller = TextEditingController();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _submit() {
    final value = _controller.text.trim();
    if (value.isEmpty) return;
    Navigator.of(context).pop(value);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Enter barcode manually'),
      content: TextField(
        controller: _controller,
        autofocus: true,
        keyboardType: TextInputType.text,
        textInputAction: TextInputAction.done,
        decoration: const InputDecoration(hintText: 'Barcode value'),
        onSubmitted: (_) => _submit(),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Cancel'),
        ),
        FilledButton(onPressed: _submit, child: const Text('Add')),
      ],
    );
  }
}

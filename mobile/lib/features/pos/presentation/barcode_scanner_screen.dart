import 'dart:async';

import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../../../core/design/app_colors.dart';
import '../../../core/design/app_spacing.dart';
import '../../../core/design/app_typography.dart';

/// Opens the camera barcode scanner and returns the scanned or manually
/// entered barcode value, or `null` when the user closes the scanner.
Future<String?> openBarcodeScanner(BuildContext context) {
  return Navigator.of(context).push<String>(
    MaterialPageRoute<String>(builder: (_) => const BarcodeScannerScreen()),
  );
}

/// Full-screen camera barcode scanner used by the POS checkout flow.
///
/// The camera preview scans retail barcodes automatically. When the camera is
/// unavailable or permission is denied, the user can still enter the barcode
/// manually from the same screen.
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
  MobileScannerController? _controller;
  bool _handled = false;

  @override
  void initState() {
    super.initState();
    if (widget.scannerBuilder == null) {
      _controller = MobileScannerController(
        detectionSpeed: DetectionSpeed.noDuplicates,
        autoZoom: true,
      );
      WidgetsBinding.instance.addObserver(this);
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final controller = _controller;
    if (controller == null || !controller.value.hasCameraPermission) return;
    switch (state) {
      case AppLifecycleState.resumed:
        unawaited(_startCamera());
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
        _completeScan(value);
        return;
      }
    }
  }

  void _completeScan(String value) {
    final code = value.trim();
    if (_handled || code.isEmpty) return;
    _handled = true;
    final controller = _controller;
    if (controller != null) {
      unawaited(_pauseCamera());
    }
    Navigator.of(context).pop(code);
  }

  Future<void> _enterManually() async {
    await _pauseCamera();
    if (!mounted) return;
    final barcode = await showDialog<String>(
      context: context,
      builder: (_) => const _ManualBarcodeDialog(),
    );
    if (!mounted) return;
    if (barcode != null && barcode.trim().isNotEmpty) {
      _completeScan(barcode);
      return;
    }
    unawaited(_startCamera());
  }

  Rect _scanFrame(BoxConstraints constraints) {
    final width = (constraints.maxWidth - 64).clamp(180.0, 320.0).toDouble();
    const height = 170.0;
    return Rect.fromCenter(
      center: Offset(constraints.maxWidth / 2, constraints.maxHeight * 0.4),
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
        child: Padding(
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
            ],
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
              widget.scannerBuilder!(context, _completeScan)
            else
              MobileScanner(
                controller: _controller,
                onDetect: _onDetect,
                scanWindow: frame,
                tapToFocus: true,
                errorBuilder: (_, _) => const ColoredBox(color: Colors.black),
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
                    'Align the barcode inside the frame',
                    textAlign: TextAlign.center,
                    style: AppTypography.labelLarge.copyWith(
                      color: Colors.white,
                    ),
                  ),
                ),
              ),
            ),
            Positioned(
              left: AppSpacing.xl,
              right: AppSpacing.xl,
              bottom: AppSpacing.lg,
              child: SafeArea(
                top: false,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton.icon(
                        onPressed: _enterManually,
                        icon: const Icon(Symbols.keyboard),
                        label: const Text('Enter barcode manually'),
                      ),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    Text(
                      'Scanned items are added to the current sale',
                      textAlign: TextAlign.center,
                      style: AppTypography.labelSmall.copyWith(
                        color: Colors.white70,
                      ),
                    ),
                  ],
                ),
              ),
            ),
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

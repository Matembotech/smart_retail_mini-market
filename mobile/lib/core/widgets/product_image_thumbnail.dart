import 'package:cached_network_image/cached_network_image.dart';
import 'package:material_symbols_icons/symbols.dart';
import 'package:material_ui/material_ui.dart';

import '../design/app_spacing.dart';

/// Displays a cached product thumbnail loaded from Cloudinary URL stored in the DB.
///
/// Uses [CachedNetworkImage] so images load quickly and stay visible offline.
/// Falls back cleanly to a neutral placeholder icon when [imageUrl] is absent
/// or cannot be fetched.
class ProductImageThumbnail extends StatelessWidget {
  const ProductImageThumbnail({
    super.key,
    required this.imageUrl,
    this.size = 44,
    this.borderRadius = AppRadius.md,
    this.fallbackIcon = Symbols.inventory_2,
  });

  final String? imageUrl;
  final double size;
  final double borderRadius;
  final IconData fallbackIcon;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final url = imageUrl?.trim();
    final hasValidUrl =
        url != null &&
        url.isNotEmpty &&
        (url.startsWith('https://') || url.startsWith('http://'));

    return ClipRRect(
      borderRadius: BorderRadius.circular(borderRadius),
      child: Container(
        width: size,
        height: size,
        color: scheme.surfaceContainerLow,
        child: hasValidUrl
            ? CachedNetworkImage(
                imageUrl: url,
                width: size,
                height: size,
                fit: BoxFit.cover,
                placeholder: (context, _) => Center(
                  child: SizedBox(
                    width: size * 0.4,
                    height: size * 0.4,
                    child: const CircularProgressIndicator(strokeWidth: 2),
                  ),
                ),
                errorWidget: (context, _, _) => _placeholder(scheme),
              )
            : _placeholder(scheme),
      ),
    );
  }

  Widget _placeholder(ColorScheme scheme) {
    return Center(
      child: Icon(fallbackIcon, size: size * 0.52, color: scheme.primary),
    );
  }
}

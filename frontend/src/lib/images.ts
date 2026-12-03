import type { ContentImage, ImageSource } from '#lib/types.js';

export function normalizeContentImage(
	partial: Partial<ContentImage> & Pick<ContentImage, 'id' | 'image'>
): ContentImage {
	return {
		id: partial.id,
		image: partial.image,
		is_primary: partial.is_primary ?? false,
		immich_id: partial.immich_id ?? null,
		source: partial.source ?? 'upload',
		source_url: partial.source_url ?? null,
		latitude: partial.latitude ?? null,
		longitude: partial.longitude ?? null
	};
}

/** A photo that came with a picked place (an http(s) URL), shown before it is imported. */
export function externalContentImage(id: string, image: string, isPrimary = false): ContentImage {
	return normalizeContentImage({ id, image, is_primary: isPrimary, source: 'url' });
}

const IMAGE_SOURCES: readonly string[] = ['upload', 'wikipedia', 'url', 'immich'];

/** Sources this app no longer knows (images once labelled Google) show as plain URLs. */
export function defaultImageSource(source?: ImageSource | string | null): ImageSource {
	if (!source) return 'upload';
	return IMAGE_SOURCES.includes(source) ? (source as ImageSource) : 'url';
}

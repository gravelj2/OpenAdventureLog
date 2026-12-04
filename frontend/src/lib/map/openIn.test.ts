import { describe, expect, it } from 'vitest';
import {
	MAP_LINK_PRESETS,
	defaultMapLinkTemplate,
	fillMapLink,
	isUsableTemplate,
	isWebLink,
	mapAppLink,
	mapAppLinks,
	osmSearchLink,
	osmWebLink
} from './openIn';

const ANDROID = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/124 Mobile';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15';
const louvre = { latitude: 48.8606, longitude: 2.3376, name: 'Musée du Louvre (Paris)' };

describe('openIn', () => {
	it('uses geo: on Android and the OpenStreetMap website elsewhere', () => {
		expect(mapAppLink(louvre, null, ANDROID)).toBe(
			'geo:48.8606,2.3376?q=48.8606,2.3376(Mus%C3%A9e%20du%20Louvre%20%28Paris%29)'
		);
		expect(mapAppLink(louvre, null, IPHONE)).toBe(
			'https://www.openstreetmap.org/?mlat=48.8606&mlon=2.3376#map=16/48.8606/2.3376'
		);
		expect(defaultMapLinkTemplate(undefined)).toBe(MAP_LINK_PRESETS[3].template);
	});

	it("prefers the account's own template", () => {
		expect(mapAppLink(louvre, 'om://map?v=1&ll={lat},{lon}&n={name}', IPHONE)).toBe(
			'om://map?v=1&ll=48.8606,2.3376&n=Mus%C3%A9e%20du%20Louvre%20%28Paris%29'
		);
		expect(mapAppLink(louvre, 'transit://directions?to={lat},{lon}', ANDROID)).toBe(
			'transit://directions?to=48.8606,2.3376'
		);
	});

	it('ignores a template that is not a safe map link', () => {
		for (const bad of [
			'javascript:alert({lat},{lon})',
			'data:text/html,{lat}{lon}',
			'example.com/{lat}/{lon}',
			'https://example.com/{lat}',
			'https://example.com/{lat}, {lon}'
		]) {
			expect(isUsableTemplate(bad)).toBe(false);
			expect(mapAppLink(louvre, bad, IPHONE)).toBe(osmWebLink(louvre));
		}
	});

	it('needs real coordinates', () => {
		expect(fillMapLink('geo:{lat},{lon}', { latitude: null, longitude: 2 })).toBeNull();
		expect(fillMapLink('geo:{lat},{lon}', { latitude: '', longitude: '' })).toBeNull();
		expect(fillMapLink('geo:{lat},{lon}', { latitude: 91, longitude: 0 })).toBeNull();
		expect(fillMapLink('geo:{lat},{lon}', { latitude: '0', longitude: '0' })).toBe('geo:0,0');
	});

	it('names an unnamed place by its coordinates', () => {
		expect(fillMapLink('x:{lat},{lon}/{name}', { latitude: 1.5, longitude: -2 })).toBe(
			'x:1.5,-2/1.5%2C-2'
		);
	});

	it('builds web search links and tells web links from app links', () => {
		expect(osmSearchLink('Gare du Nord')).toBe(
			'https://www.openstreetmap.org/search?query=Gare%20du%20Nord'
		);
		expect(isWebLink('https://www.openstreetmap.org/')).toBe(true);
		expect(isWebLink('geo:1,2')).toBe(false);
	});

	it('offers one link per chosen app, in order', () => {
		const links = mapAppLinks(
			louvre,
			'om://map?v=1&ll={lat},{lon}&n={name} transit://directions?to={lat},{lon} myapp://go?{lat},{lon}',
			IPHONE
		);
		expect(links.map((link) => link.preset)).toEqual(['organic', 'transit', null]);
		expect(links[1].href).toBe(`transit://directions?to=${louvre.latitude},${louvre.longitude}`);
	});
});

import type { LayoutServerLoad } from './$types';

export const load: LayoutServerLoad = async (event) => {
	// Both badge counts arrive with the session lookup in the auth hook: no extra requests.
	const user = event.locals.user ?? null;
	return {
		user,
		locale: event.locals.locale,
		pendingInviteCount: user ? (event.locals.pendingInviteCount ?? 0) : 0,
		unreadCommentCount: user ? (event.locals.unreadCommentCount ?? 0) : 0
	};
};

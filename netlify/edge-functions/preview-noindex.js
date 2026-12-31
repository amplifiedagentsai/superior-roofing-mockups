// Keep Netlify preview hosts out of search until DNS points at this site.
// Custom domains such as www.superiorroofs.com are left indexable.
export default async (request, context) => {
  const response = await context.next();
  const host = new URL(request.url).hostname.toLowerCase();
  if (host === "netlify.app" || host.endsWith(".netlify.app")) {
    const headers = new Headers(response.headers);
    headers.set("X-Robots-Tag", "noindex, nofollow");
    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers,
    });
  }
  return response;
};

export const config = { path: "/*" };

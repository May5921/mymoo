/** Resolve all requests under the actual app directory (root or reverse-proxied subpath). */
export function apiUrl(path:string):string{
 return new URL("api/"+path.replace(/^\/+/,""),new URL("./",window.location.href)).pathname;
}

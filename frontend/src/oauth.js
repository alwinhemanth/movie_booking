import { api } from './api.js'

// The browser's half of signing in with an external account (Google by default): the OAuth 2.1
// authorization code flow with PKCE. The other half is backend/app/oauth.py.
//
// startSignIn() makes three random values and keeps them in this tab only:
//   state     goes to the provider and comes back. It proves the answer belongs to the sign-in
//             this tab started, and not to one somebody else is trying to push onto this browser.
//   nonce     the provider puts it inside the ID token, where the backend checks it.
//   verifier  the PKCE secret. Only its SHA-256 hash (the code challenge) goes to the provider.
//             The verifier itself goes to the backend at the end, so the one-time code in the
//             address bar is useless to anyone who does not also have the verifier.
// finishSignIn() runs on /login/callback, where the provider sends the browser back.

const FLOW_KEY = 'booking.oauth'

const base64url = (bytes) =>
  btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
const randomString = () => base64url(crypto.getRandomValues(new Uint8Array(32))) // 43 characters

export const callbackUrl = () => `${window.location.origin}/login/callback`

/** Leave for the provider's sign-in page. `provider` is an entry of GET /api/auth/providers;
 * `next` is the page of this site to open once signed in. */
export async function startSignIn(provider, next = '/') {
  const redirectUri = callbackUrl()
  if (!provider.redirect_uris.includes(redirectUri)) {
    const allowed = provider.redirect_uris.map((uri) => new URL(uri).origin).join(' or ')
    throw new Error(`Signing in with ${provider.name} is set up for ${allowed}. Open the site at that address to use it.`)
  }
  if (!window.crypto?.subtle) {
    throw new Error(`Signing in with ${provider.name} needs a secure (https) page.`)
  }
  const flow = { issuer: provider.issuer, state: randomString(), nonce: randomString(), verifier: randomString(), redirectUri, next }
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(flow.verifier))
  sessionStorage.setItem(FLOW_KEY, JSON.stringify(flow))

  const url = new URL(provider.authorization_endpoint)
  const params = {
    response_type: 'code', // the authorization code flow; never the implicit flow
    client_id: provider.client_id,
    redirect_uri: redirectUri,
    scope: provider.scope,
    state: flow.state,
    nonce: flow.nonce,
    code_challenge: base64url(new Uint8Array(digest)),
    code_challenge_method: 'S256',
  }
  for (const [name, value] of Object.entries(params)) url.searchParams.set(name, value)
  window.location.assign(url)
}

// A page load finishes its sign-in once, however often the callback page asks (React's
// development mode mounts it twice).
const finishing = new Map()

/** Finish the sign-in described by the callback page's query string. Resolves to
 * { session, next }: the customer's session and the page to open. */
export function finishSignIn(search) {
  if (!finishing.has(search)) finishing.set(search, finish(search))
  return finishing.get(search)
}

async function finish(search) {
  const answer = new URLSearchParams(search)
  let flow = null
  try {
    flow = JSON.parse(sessionStorage.getItem(FLOW_KEY))
  } catch { /* treated as no sign-in in progress */ }
  sessionStorage.removeItem(FLOW_KEY) // a sign-in can be finished once

  // Nothing in the answer is believed until `state` matches what this tab sent.
  if (!flow || !answer.get('state') || answer.get('state') !== flow.state) {
    throw new Error('This sign-in link is not valid any more. Please start again.')
  }
  if (answer.get('iss') && answer.get('iss') !== flow.issuer) {
    throw new Error('The sign-in answer came from an unexpected provider. Please start again.')
  }
  const error = answer.get('error')
  if (error) {
    throw new Error(error === 'access_denied' ? 'Sign-in was cancelled.'
      : `Sign-in did not work${/^[a-z_]{1,40}$/.test(error) ? ` (${error})` : ''}. Please try again.`)
  }
  if (!answer.get('code')) throw new Error('This sign-in link is not valid any more. Please start again.')

  const session = await api('/api/auth/oauth/login', {
    method: 'POST',
    body: { code: answer.get('code'), code_verifier: flow.verifier, redirect_uri: flow.redirectUri, nonce: flow.nonce },
  })
  // Only ever a page of this site.
  const next = typeof flow.next === 'string' && flow.next.startsWith('/') && !flow.next.startsWith('//') ? flow.next : '/'
  return { session, next }
}

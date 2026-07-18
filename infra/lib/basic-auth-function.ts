/**
 * CloudFront Function source for HTTP basic-auth gating.
 *
 * Runs at viewer-request: checks Authorization header against a baked-in
 * base64("username:password") string. Rotation = redeploy with a new value.
 *
 * Limitations of CloudFront Functions:
 *   - No async, no fetch, no crypto.subtle
 *   - 10KB code limit, ~1ms CPU budget
 *   - Pure ES5.1 + a small CloudFront-specific helper API
 *
 * The expected credential is interpolated at synth time. Keep this file in
 * sync with the contract: `Authorization: Basic base64(user:pass)`.
 */

export function basicAuthFunctionCode(expectedB64: string): string {
  // The function runs in CloudFront's V8 sandbox — no template literals with
  // backticks beyond what's emitted into the source string.
  return `function handler(event) {
  var request = event.request;
  var headers = request.headers;

  var expected = "Basic ${expectedB64}";
  var got = headers.authorization && headers.authorization.value;

  if (got === expected) {
    return request;
  }

  return {
    statusCode: 401,
    statusDescription: 'Unauthorized',
    headers: {
      'www-authenticate': { value: 'Basic realm="TradingAgents"' },
      'cache-control': { value: 'no-store' }
    }
  };
}`;
}

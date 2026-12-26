// Browser adapter for a same-site HTTPS API. Session secrets stay in HttpOnly cookies.
export function identityClient(origin = location.origin) {
  const base = new URL('/api/v1/', origin)
  async function request(path, method = 'GET', data) {
    const response = await fetch(new URL(path, base), {
      method,
      credentials: 'include',
      cache: 'no-store',
      headers: method === 'GET' ? {} : {
        'Content-Type': 'application/json',
        'X-Bimketha-CSRF': '1',
      },
      body: JSON.stringify(data),
    })
    const body = response.status === 204 ? null : await response.json()
    if (!response.ok) {
      throw Object.assign(new Error(body.message), {
        status: response.status, code: body.code, fields: body.field_errors,
        requestId: body.request_id,
      })
    }
    return body
  }
  return {
    register: (email, name) => request('auth/challenge', 'POST', { purpose: 'register', email, name }),
    login: email => request('auth/challenge', 'POST', { purpose: 'login', email }),
    recover: email => request('auth/challenge', 'POST', { purpose: 'recover', email }),
    verify: (email, code) => request('auth/verify', 'POST', { email, code }),
    profile: () => request('auth/me'),
    rename: (name, version) => request('auth/me', 'PATCH', { name, version }),
    logout: () => request('auth/logout', 'POST'),
    staff: outlet => request('outlets/' + encodeURIComponent(outlet) + '/staff'),
  }
}

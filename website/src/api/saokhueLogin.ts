/**
 * Typed API client for MyIQ CLI (`myiq-cli`) interactive dashboard sign-in.
 *
 * Uses the blessed `apiTransport` from `./apiTransport` so every request carries
 * `X-Session-Key`, CSRF origin headers, and runs through the shared `ApiError` /
 * session-recovery pipeline.
 */
import './client'
import { apiTransport } from './apiTransport'

export interface MyIQLoginStatus {
  authenticated: boolean
  user_id: string
  email: string
  base_url: string
  auth_method: string
  client_id: string
  default_model: string
  models: string[]
  expires_at: number | null
  expired: boolean
  has_refresh_token: boolean
  auth_path: string
}

export interface MyIQDeviceSession {
  ok: boolean
  login_id: string
  user_code: string
  verification_uri: string
  verification_uri_complete: string
  interval: number
  expires_in: number
}

export type MyIQDevicePollResult =
  | { ok: boolean; status: 'pending'; slow_down?: boolean }
  | ({ ok: boolean; status: 'authorized' } & MyIQLoginStatus)

export const myiqLoginApi = {
  status: (probe = false): Promise<MyIQLoginStatus> => {
    const qs = probe ? '?probe=1' : ''
    return apiTransport.get(`/api/myiq-login${qs}`).then(apiTransport.j) as Promise<MyIQLoginStatus>
  },

  loginSso: (params?: {
    base_url?: string
    default_model?: string
    open_browser?: boolean
  }): Promise<MyIQLoginStatus & { ok: boolean }> =>
    apiTransport
      .post('/api/myiq-login/sso', params ?? {})
      .then(apiTransport.j) as Promise<MyIQLoginStatus & { ok: boolean }>,

  deviceStart: (params?: {
    base_url?: string
    default_model?: string
  }): Promise<MyIQDeviceSession> =>
    apiTransport
      .post('/api/myiq-login/device/start', params ?? {})
      .then(apiTransport.j) as Promise<MyIQDeviceSession>,

  devicePoll: (login_id: string): Promise<MyIQDevicePollResult> =>
    apiTransport
      .post('/api/myiq-login/device/poll', { login_id })
      .then(apiTransport.j) as Promise<MyIQDevicePollResult>,

  loginPassword: (params: {
    base_url?: string
    username: string
    password: string
    default_model?: string
    login_endpoint?: string
  }): Promise<MyIQLoginStatus & { ok: boolean }> =>
    apiTransport
      .post('/api/myiq-login/password', params)
      .then(apiTransport.j) as Promise<MyIQLoginStatus & { ok: boolean }>,

  loginToken: (params: {
    base_url?: string
    token: string
    user_id?: string
    default_model?: string
    verify?: boolean
  }): Promise<MyIQLoginStatus & { ok: boolean }> =>
    apiTransport
      .post('/api/myiq-login/token', params)
      .then(apiTransport.j) as Promise<MyIQLoginStatus & { ok: boolean }>,

  setModel: (default_model: string): Promise<MyIQLoginStatus & { ok: boolean }> =>
    apiTransport
      .post('/api/myiq-login/model', { default_model })
      .then(apiTransport.j) as Promise<MyIQLoginStatus & { ok: boolean }>,

  logout: (): Promise<MyIQLoginStatus & { ok: boolean; removed: boolean }> =>
    apiTransport
      .post('/api/myiq-login/logout', {})
      .then(apiTransport.j) as Promise<MyIQLoginStatus & { ok: boolean; removed: boolean }>,
}


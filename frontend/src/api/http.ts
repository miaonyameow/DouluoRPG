export async function request(url: string, init?: RequestInit): Promise<Response> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res;
}

export async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await request(url, init);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

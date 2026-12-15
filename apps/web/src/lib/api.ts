// Without NEXT_PUBLIC_API_URL the browser talks to the API on the host that served the page,
// so a phone that opened http://<LAN address>:3000 reaches the API on the same machine.
export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ||
  (typeof window === "undefined"
    ? "http://127.0.0.1:5001/api"
    : `${window.location.protocol}//${window.location.hostname}:5001/api`);

export type UserRole = "admin" | "institution" | "student" | "verifier";

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  institution_name?: string | null;
  student_id?: string | null;
  wallet?: string | null;
  created_at?: string;
}

export interface DemoAccount {
  email: string;
  password: string;
  role: UserRole;
  name?: string;
}

export interface RegisterInput {
  name: string;
  email: string;
  password: string;
  role: Exclude<UserRole, "admin">;
  institution_name?: string;
  student_id?: string;
}

export interface ProfileUpdate {
  name?: string;
  institution_name?: string;
}

export interface ComparisonRow {
  document_value?: string | null;
  official_registry?: string | null;
  similarity?: number;
  match: boolean | null;
}

export interface VerificationJob {
  id: string;
  status: "queued" | "running" | "done";
  created_at: string;
  updated_at: string;
  files: Array<{name:string; status:string; verdict?:string; record_id?:string; doc_hash?:string; error?:string}>;
}

export interface CredentialConflict {
  platform: string;
  issuer_id: string;
  count: number;
  documents: Array<{doc_hash:string; record_id?:string; filename?:string; name?:string; course?:string; verdict?:string}>;
}

export interface VerificationResult {
  verdict: "VERIFIED" | "SUSPICIOUS" | "FAKE" | "FORGED" | "REVOKED" | "UNVERIFIED" | "NOT_FOUND" | string;
  verdict_code?: number;
  verdict_color?: "green" | "yellow" | "red" | string;
  rule?: string;
  second_reading?: string; // the engine that read the document again when the first reading was unsure
  confidence_score?: number;
  extraction_confidence?: number;
  match_score?: number;
  doc_hash?: string;
  source?: string;
  details?: string;
  message?: string;
  reason?: string;
  qr_payload?: string;
  verification_scope?: "document" | "qr";
  record_id?: string;
  persisted_record?: DBRecord;
  saved_to_db?: boolean;
  extracted_fields?: {
    name?: string;
    course?: string;
    cert_id?: string;
    date?: string;
    platform?: string;
    verification_url?: string;
    issuer?: string;
    institution?: string;
  };
  scraped_data?: {
    student_name?: string;
    course_name?: string;
    issue_date?: string;
  };
  certificate?: {
    cert_id?: string;
    student_name?: string;
    student_id?: string;
    course_name?: string;
    issue_date?: string;
    grade?: string;
    institution_name?: string;
    platform?: string;
    cert_hash?: string;
    status?: string;
    tx_hash?: string;
    ipfs_cid?: string;
    verification_url?: string;
  };
  verification_url?: string;
  verification_link_opened?: string;
  framework_used?: string;
  comparison?: Record<string, ComparisonRow> | null;
  audit_trail?: Array<{
    step: string;
    status?: string;
    platform?: string;
    timestamp?: string;
  }>;
}

export interface DBRecord {
  _id?: string;
  cert_id?: string;
  cert_hash?: string;
  student_name?: string;
  student_id?: string;
  student_email?: string;
  course_name?: string;
  institution_name?: string;
  platform?: string;
  certificate_type?: string;
  verification_scope?: "document" | "qr";
  institution_assignments?: { institution_id: string; institution_name: string; student_id?: string | null; needs_review?: boolean }[];
  assignment_needs_review?: boolean;
  is_institution_assignment?: boolean;
  portfolio_institution_name?: string;
  portfolio_student_id?: string | null;
  can_revoke?: boolean;
  has_upload?: boolean;
  has_issued_document?: boolean;
  issued_document_hash?: string;
  document_content_type?: string;
  filename?: string;
  claimed_cert_id?: string;
  issue_date?: string;
  status?: string;
  is_revoked?: boolean;
  confidence_score?: number;
  comparison?: Record<string, ComparisonRow> | null;
  created_at?: string;
  verified_at?: string;
  verification_link_opened?: string;
  framework_used?: string;
  details?: string;
  tx_hash?: string;
  grade?: string;
  revocation_reason?: string;
  verification_url?: string;
  source?: string;
}

// Item shape of GET /certificate/vault
export interface VaultItem {
  id: string;
  student_name?: string;
  title?: string;
  issuer?: string;
  type?: string;
  status?: string;
  hash?: string;
  date?: string;
}

export interface IssueResult {
  success: boolean;
  cert_id: string;
  cert_hash: string;
  tx_hash?: string | null;
  has_issued_document?: boolean;
  document_hash?: string | null;
  filename?: string | null;
  // Public verification page (printed in the certificate's QR code), on this machine's LAN address
  verification_url: string;
  message: string;
}

export interface StatsData {
  total_records: number;
  verified_count: number;
  first_party_count: number;
  third_party_count: number;
  revoked_count: number;
  platforms: { [key: string]: number };
  recent_verifications?: Array<{
    id?: string;
    student_name?: string;
    course_name?: string;
    platform?: string;
    status?: string;
    hash?: string;
    date?: string;
  }>;
}

export interface SystemHealth {
  status: string;
  service: string;
  ocr_engine?: string;
  database?: string;
  uptime?: string;
}

export interface VerificationHistoryItem {
  _id?: string;
  id?: string;
  query_type?: string;
  query_value?: string;
  cert_hash?: string;
  verdict?: string;
  source?: string;
  timestamp?: string;
  details?: string;
}

export interface ActivityItem {
  id: string;
  type: "verification" | "issuance" | "revocation" | "audit";
  action: string;
  target: string;
  verdict?: string;
  timestamp: string;
}

export interface InstitutionItem {
  id: string;
  name: string;
  institution_name?: string;
  official_email?: string;
  website?: string;
  address?: string;
  contact?: string;
  verification_domain?: string;
  status: string;
  credentials_count?: number;
  students_count?: number;
}

export interface StudentItem {
  student_id: string;
  student_name: string;
  email?: string;
  institution?: string;
  credentials_count?: number;
  last_active?: string;
  status?: string;
}

export interface InstitutionChoice {
  id: string;
  name: string;
  official_email?: string;
}

export interface InstitutionStudent {
  key: string;
  student_name: string;
  student_id?: string;
  email?: string;
  institution_name?: string;
  credentials_count: number;
  active_count: number;
  revoked_count: number;
  review_count?: number;
  institution_id?: string;
  certificates?: DBRecord[];
}

export interface InstitutionStudentsResponse {
  students: InstitutionStudent[];
  total: number;
  total_students: number;
  total_certificates: number;
  revoked_count: number;
}

export interface CourseInput {
  request_id: string; course_name: string; course_code: string; department: string; cohort: string;
  course_start: string; completion_date: string; issue_date: string; duration: string;
  signatory_name: string; signatory_title: string; roster: string;
}
export interface CourseMember {student_name:string;student_id:string;student_email?:string;grade?:string;status?:string;cert_id?:string;verification_url?:string;error?:string}
export interface CoursePreview {course:Omit<CourseInput,"request_id"|"roster">;students:CourseMember[];total:number;template_filename:string}
export interface CourseBatch {batch_id:string;course:Omit<CourseInput,"request_id"|"roster">;students:CourseMember[];issued_count:number;status:string}

export interface IssueInput {
  student_name: string;
  student_id: string;
  course_name: string;
  grade?: string;
  issue_date?: string;
  student_email?: string;
  student_wallet?: string;
}

// The API answers errors with {"error": message}; a lookup that finds nothing answers 404 with its
// NOT_FOUND verdict, which the error keeps as `body`
export class ApiError extends Error {
  status: number;
  body: Record<string, unknown>;

  constructor(body: { error?: string; message?: string }, status: number) {
    super(body.error || body.message || `HTTP ${status}: Request failed`);
    this.status = status;
    this.body = body;
  }
}

// -------------------------------------------------------------
// In-Memory Request Cache & In-Flight Promise Deduplication Layer
// -------------------------------------------------------------
interface CacheEntry<T> {
  data: T;
  timestamp: number;
}

class ApiCache {
  revision = 0;
  private cache = new Map<string, CacheEntry<unknown>>();
  private inFlight = new Map<string, Promise<unknown>>();

  get<T>(key: string, ttlMs: number): T | null {
    const entry = this.cache.get(key);
    if (!entry) return null;
    if (Date.now() - entry.timestamp > ttlMs) {
      this.cache.delete(key);
      return null;
    }
    return entry.data as T;
  }

  set<T>(key: string, data: T): void {
    if (this.cache.size >= 128) {
      const oldest = this.cache.keys().next().value;
      if (oldest !== undefined) this.cache.delete(oldest);
    }
    this.cache.set(key, { data, timestamp: Date.now() });
  }

  getInFlight<T>(key: string): Promise<T> | null {
    return (this.inFlight.get(key) as Promise<T>) || null;
  }

  setInFlight<T>(key: string, promise: Promise<T>): void {
    this.inFlight.set(key, promise);
    // Both outcomes only clear the entry; the caller handles a rejection of `promise` itself
    const clear = () => this.inFlight.delete(key);
    promise.then(clear, clear);
  }

  invalidate(pattern?: string): void {
    if (!pattern) {
      this.revision += 1;
      this.cache.clear();
      return;
    }
    for (const key of this.cache.keys()) {
      if (key.includes(pattern)) {
        this.cache.delete(key);
      }
    }
  }
}

const apiCache = new ApiCache();

const TOKEN_KEY = "artportal_token";

function storedToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

function jsonBody(payload: unknown): RequestInit {
  return { headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) };
}

function fileBody(fields: Record<string, string | Blob>): RequestInit {
  const form = new FormData();
  Object.entries(fields).forEach(([key, value]) => form.append(key, value));
  return { body: form };
}

// -------------------------------------------------------------
// Core ApiService: every call goes through request(), which sends the session token
// -------------------------------------------------------------
class ApiService {
  private token: string | null = storedToken();
  private sessionEnded: () => void = () => {};

  private setToken(token: string | null): void {
    this.token = token;
    apiCache.invalidate();
    try {
      if (token) localStorage.setItem(TOKEN_KEY, token);
      else localStorage.removeItem(TOKEN_KEY);
    } catch (e) {
      console.warn("Could not persist the session token:", e);
    }
  }

  // Called when the API rejects the stored token (expired or signed by another server)
  onSessionEnded(listener: () => void): void {
    this.sessionEnded = listener;
  }

  private async request<T>(endpoint: string, options?: RequestInit, ttlMs = 0): Promise<T> {
    const isGet = !options || !options.method || options.method === "GET";
    const revision = apiCache.revision;
    const cacheKey = `${revision}:${endpoint}_${typeof options?.body === "string" ? options.body : ""}`;

    if (isGet && ttlMs > 0) {
      const cached = apiCache.get<T>(cacheKey, ttlMs);
      if (cached) return cached;
    }

    if (isGet) {
      const pending = apiCache.getInFlight<T>(cacheKey);
      if (pending) return pending;
    }

    const sentToken = this.token;
    const headers = new Headers(options?.headers);
    headers.set("Accept", "application/json");
    if (sentToken) headers.set("Authorization", `Bearer ${sentToken}`);

    const promise = (async () => {
      const res = await fetch(`${API_BASE}${endpoint}`, { ...options, headers });
      const data = await res.json().catch(() => ({ error: "Invalid JSON response" }));

      if (res.status === 401 && sentToken && sentToken === this.token) {
        this.setToken(null);
        this.sessionEnded();
      }
      if (!res.ok) {
        throw new ApiError(data, res.status);
      }
      if (isGet && ttlMs > 0 && revision === apiCache.revision) {
        apiCache.set(cacheKey, data);
      }
      if (!isGet) apiCache.invalidate();
      return data as T;
    })();

    if (isGet) {
      apiCache.setInFlight(cacheKey, promise);
    }

    return promise;
  }

  // ---- Profiles and sessions ----

  // Sign-in, sign-up and profile edits all answer {token, user}; the token carries the profile
  private async signIn(endpoint: string, init: RequestInit): Promise<UserProfile> {
    const data = await this.request<{ token: string; user: UserProfile }>(endpoint, init);
    this.setToken(data.token);
    return data.user;
  }

  async login(email: string, password: string): Promise<UserProfile> {
    return this.signIn(`/auth/login`, { method: "POST", ...jsonBody({ email, password }) });
  }

  async register(input: RegisterInput): Promise<UserProfile> {
    return this.signIn(`/auth/register`, { method: "POST", ...jsonBody(input) });
  }

  logout(): void {
    this.setToken(null);
  }

  // The signed-in profile, or null when signed out. Only a rejected token (401) ends the session;
  // an unreachable API keeps the token for the next page load.
  async currentUser(): Promise<UserProfile | null> {
    if (!this.token) return null;
    try {
      return await this.request<UserProfile>(`/auth/me`);
    } catch (e) {
      console.warn("Could not restore the session:", e);
      return null;
    }
  }

  async updateProfile(updates: ProfileUpdate): Promise<UserProfile> {
    return this.signIn(`/auth/me`, { method: "PATCH", ...jsonBody(updates) });
  }

  async getUsers(): Promise<UserProfile[]> {
    const data = await this.request<{ users: UserProfile[] }>(`/auth/users`);
    return data.users;
  }

  async getDemoAccounts(): Promise<DemoAccount[]> {
    const data = await this.request<{ accounts: DemoAccount[] }>(`/auth/demo-accounts`, undefined, 60000);
    return data.accounts;
  }

  // ---- Verification ----

  async evaluateCertificate(file: File, engine: string, forceRecheck = false): Promise<VerificationResult> {
    apiCache.invalidate();
    return this.request<VerificationResult>(`/verify/evaluate`, {
      method: "POST",
      ...fileBody({ file, engine, force_recheck: String(forceRecheck) }),
    });
  }

  async createVerificationJob(files: File[], engine: string, fresh: boolean): Promise<VerificationJob> {
    const body = new FormData();
    for (const file of files) body.append("files", file);
    body.append("engine", engine);
    body.append("fresh", String(fresh));
    return this.request<VerificationJob>(`/verify/jobs`, {method:"POST", body});
  }

  async getVerificationJob(id: string): Promise<VerificationJob> {
    return this.request<VerificationJob>(`/verify/jobs/${encodeURIComponent(id)}`);
  }

  async retryVerificationJob(id: string): Promise<VerificationJob> {
    return this.request<VerificationJob>(`/verify/jobs/${encodeURIComponent(id)}/retry`, {method:"POST"});
  }

  async cancelVerificationJob(id: string): Promise<VerificationJob> {
    return this.request<VerificationJob>(`/verify/jobs/${encodeURIComponent(id)}/cancel`, {method:"POST"});
  }

  async getCredentialConflicts(): Promise<{alerts:CredentialConflict[]; total:number}> {
    return this.request(`/verify/conflicts`);
  }

  // Photo, screenshot or PDF containing a QR code; the API decodes it and verifies what it points to
  async scanQr(image: File): Promise<VerificationResult> {
    apiCache.invalidate();
    return this.request<VerificationResult>(`/verify/scan-qr`, {
      method: "POST",
      ...fileBody({ file: image }),
    });
  }

  async verifyById(certId: string): Promise<VerificationResult> {
    return this.request<VerificationResult>(
      `/verify/id/${encodeURIComponent(certId.trim())}`,
      undefined,
      15000
    );
  }

  async verifyByHash(hash: string): Promise<VerificationResult> {
    return this.request<VerificationResult>(
      `/verify/hash`,
      { method: "POST", ...jsonBody({ hash: hash.trim() }) },
      15000
    );
  }

  // Verify an external credential by its public verification link
  async verifyByUrl(url: string, engine: string = "rapidocr"): Promise<{ verdict: string; verification: VerificationResult }> {
    return this.request(`/cross-verify/url`, {
      method: "POST",
      ...jsonBody({ verification_url: url, engine }),
    });
  }

  // Available document readers
  async getEngines(): Promise<Record<string, { available: boolean; label: string; model?: string; missing?: string }>> {
    return this.request(`/verify/engines`, undefined, 30000);
  }

  // Re-verify an existing record (returns the backend's fresh verdict unchanged)
  async reverifyRecord(record: DBRecord): Promise<VerificationResult> {
    apiCache.invalidate();

    if (record.has_upload && record.cert_id) {
      return this.request<VerificationResult>(`/certificates/${encodeURIComponent(record.cert_id)}/reverify`, { method: "POST" });
    }
    if (record.cert_id) {
      return this.verifyById(record.cert_id);
    }
    if (record.cert_hash) {
      return this.verifyByHash(record.cert_hash);
    }
    if (record.verification_link_opened) {
      const data = await this.request<{ verdict: string; verification: VerificationResult }>(`/cross-verify/url`, {
        method: "POST",
        ...jsonBody({ verification_url: record.verification_link_opened }),
      });
      return data.verification;
    }
    throw new Error("Cannot re-verify: Record missing Identifier, Hash, or Verification Link");
  }

  async getVerificationHistory(limit = 50): Promise<{ history: VerificationHistoryItem[]; total: number }> {
    return this.request(`/verify/history?limit=${limit}`, undefined, 10000);
  }

  async getActivity(limit = 30): Promise<{ activity: ActivityItem[] }> {
    return this.request(`/verify/activity?limit=${limit}`, undefined, 10000);
  }

  // ---- Registry records ----

  async getRecords(params?: {
    q?: string;
    platform?: string;
    status?: string;
    limit?: number;
  }): Promise<{ records: DBRecord[]; total: number }> {
    const query = new URLSearchParams();
    if (params?.q) query.append("q", params.q);
    if (params?.platform && params.platform !== "ALL") query.append("platform", params.platform);
    if (params?.status && params.status !== "ALL") query.append("status", params.status);
    if (params?.limit) query.append("limit", params.limit.toString());

    const queryString = query.toString() ? `?${query.toString()}` : "";
    return this.request(`/certificates/records${queryString}`, undefined, 12000);
  }

  async getStats(): Promise<StatsData> {
    return this.request<StatsData>(`/certificates/stats`, undefined, 20000);
  }

  async getCertificate(hashOrId: string): Promise<{ certificate: DBRecord }> {
    return this.request(`/certificates/${encodeURIComponent(hashOrId.trim())}`, undefined, 20000);
  }

  // Institution / admin profiles only; the issuing institution comes from the signed-in profile
  async issueCertificate(payload: IssueInput, file?: File): Promise<IssueResult> {
    apiCache.invalidate();
    if (file) {
      return this.request(`/certificate/issue-document`, {
        method: "POST", ...fileBody({ ...payload, file }),
      });
    }
    return this.request(`/certificate/issue`, { method: "POST", ...jsonBody(payload) });
  }

  async getInstitutionAssignmentOptions(): Promise<{ institutions: InstitutionChoice[] }> {
    return this.request(`/institution/assignment-options`);
  }

  async addCertificateToInstitution(identifier: string, payload: { institution_id: string; student_id?: string }): Promise<{ success: boolean; certificate: DBRecord; institution: InstitutionChoice; student_name: string; message: string }> {
    return this.request(`/certificate/${encodeURIComponent(identifier)}/institution`, { method: "POST", ...jsonBody(payload) });
  }

  async getInstitutionStudents(q = "", offset = 0, limit = 12): Promise<InstitutionStudentsResponse> {
    const query = new URLSearchParams({ q, offset: String(offset), limit: String(limit) });
    return this.request(`/institution/students?${query}`);
  }

  async getInstitutionStudent(key: string): Promise<{ student: InstitutionStudent }> {
    return this.request(`/institution/students/${encodeURIComponent(key)}`);
  }

  async getInstitutionRecords(q = "", offset = 0): Promise<{ records: DBRecord[]; total: number }> {
    const query = new URLSearchParams({ q, offset: String(offset), limit: "20" });
    return this.request(`/institution/records?${query}`);
  }

  courseTemplateUrl(): string { return `${API_BASE}/certificate/course-template`; }
  async previewCourse(payload:CourseInput, template?:File): Promise<CoursePreview> {
    return this.request(`/certificate/issue-course`, {method:"POST", ...fileBody({payload:JSON.stringify(payload),preview:"true",...(template?{template}:{})})});
  }
  async issueCourse(payload:CourseInput, template?:File): Promise<CourseBatch> {
    return this.request(`/certificate/issue-course`, {method:"POST", ...fileBody({payload:JSON.stringify(payload),...(template?{template}:{})})});
  }
  async getCourseBatches(): Promise<{batches:CourseBatch[]}> {return this.request(`/certificate/course-batches`);}
  async resumeCourseBatch(batchId:string): Promise<CourseBatch> {return this.request(`/certificate/course-batches/${encodeURIComponent(batchId)}/resume`,{method:"POST"});}
  async downloadCourseDocuments(batchId:string): Promise<Blob> {
    const response=await fetch(`${API_BASE}/certificate/course-batches/${encodeURIComponent(batchId)}/documents`,{headers:this.token?{Authorization:`Bearer ${this.token}`}:{}});
    if(!response.ok) throw new ApiError(await response.json().catch(()=>({error:"Download failed"})),response.status);
    return response.blob();
  }

  async revokeCertificate(payload: {
    cert_id?: string;
    cert_hash?: string;
    reason?: string;
  }): Promise<{ success: boolean; cert_id: string; tx_hash?: string; message: string }> {
    apiCache.invalidate();
    return this.request(`/certificate/revoke`, { method: "POST", ...jsonBody(payload) });
  }

  // The signed-in student's certificates
  async getVaultCredentials(): Promise<{ credentials: VaultItem[] }> {
    return this.request(`/certificate/vault`, undefined, 20000);
  }

  uploadedDocumentUrl(identifier: string): string {
    return `${API_BASE}/certificates/${encodeURIComponent(identifier)}/document`;
  }

  // The issued certificate as a PNG (with the verification QR code)
  certificateImageUrl(certId: string): string {
    return `${API_BASE}/certificate/${encodeURIComponent(certId)}/image`;
  }

  certificateQrUrl(certId: string): string {
    return `${API_BASE}/verify/qr/${encodeURIComponent(certId)}`;
  }

  async deleteCertificate(identifier: string): Promise<{ success: boolean; message: string }> {
    apiCache.invalidate();
    return this.request(`/certificates/${encodeURIComponent(identifier.trim())}`, { method: "DELETE" });
  }

  async updateCertificate(
    identifier: string,
    updates: Partial<DBRecord>
  ): Promise<{ success: boolean; message: string; certificate: DBRecord }> {
    apiCache.invalidate();
    return this.request(`/certificates/${encodeURIComponent(identifier.trim())}`, {
      method: "PATCH",
      ...jsonBody(updates),
    });
  }

  async getInstitutions(): Promise<{ institutions: InstitutionItem[] }> {
    return this.request(`/institution/list`, undefined, 15000);
  }

  async getStudents(): Promise<{ students: StudentItem[] }> {
    return this.request(`/certificate/students`, undefined, 15000);
  }

  // ---- System ----

  // Kill switch: stops the web portal and the API (with its blockchain)
  async shutdownAll(): Promise<{ success: boolean; stopped: { pid: number; name: string }[] }> {
    return this.request(`/system/shutdown`, { method: "POST" });
  }

  // Reset button: deletes everything created since setup and restores the seeded data (database and blockchain)
  async resetDemo(): Promise<{ success: boolean; removed: Record<string, number>; blockchain: string }> {
    apiCache.invalidate();
    return this.request(`/system/reset`, { method: "POST" });
  }

  // Backend health (10s TTL, skipped while the tab is hidden)
  async checkHealth(): Promise<SystemHealth> {
    if (typeof document !== "undefined" && document.hidden) {
      return { status: "ok", service: "cert-verifier-api" };
    }
    try {
      const data = await this.request<{ service?: string }>(`/health`, undefined, 10000);
      return { status: "ok", service: data.service || "cert-verifier-api" };
    } catch {
      return { status: "offline", service: "backend-api" };
    }
  }

  clearCache(): void {
    apiCache.invalidate();
  }
}

export const api = new ApiService();

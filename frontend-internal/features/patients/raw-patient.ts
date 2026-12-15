export type RawSource = "asik";

export type ComparisonValue = string | null | boolean;

export interface PatientItem {
  merged_key: string;
  merged_value: ComparisonValue;
  question: string;
}

export interface PatientGroup {
  key: string;
  label: string;
  items: PatientItem[];
}

export interface PatientSection {
  key: string;
  label: string;
  items: PatientItem[];
  groups: PatientGroup[];
}

export interface PatientTable {
  key: string;
  tabLabel: string;
  tableLabel: string;
  headers: string[];
  rows: Record<string, string | null>[];
}

export interface BuiltPatient {
  nik: string | null;
  source: RawSource;
  sections: PatientSection[];
  tables: PatientTable[];
}

type JsonRecord = Record<string, unknown>;

function isRecord(value: unknown): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asRecord(value: unknown): JsonRecord {
  return isRecord(value) ? value : {};
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function cleanLabel(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

function toComparisonValue(value: unknown): ComparisonValue {
  if (value === null || value === undefined) return null;
  if (typeof value === "boolean") return value;
  if (typeof value === "string") return value;
  if (typeof value === "number") return String(value);
  return JSON.stringify(value);
}

function walkLeaves(
  value: unknown,
  path: string[] = [],
): Array<{ path: string[]; value: unknown }> {
  if (isRecord(value)) {
    return Object.entries(value).flatMap(([key, child]) =>
      walkLeaves(child, [...path, key]),
    );
  }
  if (Array.isArray(value)) {
    return value.flatMap((child, index) =>
      walkLeaves(child, [...path, String(index + 1)]),
    );
  }
  return path.length > 0 ? [{ path, value }] : [];
}

function getNested(record: JsonRecord, keys: string[]): unknown {
  let cursor: unknown = record;
  for (const key of keys) {
    if (!isRecord(cursor)) return undefined;
    cursor = cursor[key];
  }
  return cursor;
}

function getNik(source: RawSource, raw: unknown, fallbackNik: string): string | null {
  const record = asRecord(raw);
  const value = getNested(record, ["detail_data", "data_individu", "NIK"]);
  return typeof value === "string" && value.trim() ? value : fallbackNik || null;
}

function identityMergedKey(source: RawSource, key: string): string {
  const asikMap: Record<string, string> = {
    "Tanggal Lahir": "Tanggal lahir",
    "Jenis Kelamin": "Jenis kelamin",
    "Nama Ibu/Wali": "Nama ibu/wali",
  };
  return asikMap[key] ?? key;
}

function makeItem(
  mergedKey: string,
  question: string,
  value: unknown,
): PatientItem {
  return {
    merged_key: mergedKey,
    merged_value: toComparisonValue(value),
    question,
  };
}

function flattenRecordSection(
  source: RawSource,
  record: unknown,
  questionPrefix: string,
  mergedKeyForPath: (path: string[]) => string = (path) =>
    path.at(-1) ?? "Field",
): PatientItem[] {
  return walkLeaves(record).map(({ path, value }) => {
    const cleanPath = path.map(cleanLabel);
    return makeItem(
      cleanLabel(mergedKeyForPath(cleanPath)),
      [questionPrefix, ...cleanPath].join(" > "),
      value,
    );
  });
}

function appendSection(
  sections: PatientSection[],
  key: string,
  label: string,
  items: PatientItem[],
) {
  if (items.length === 0) return;
  const existing = sections.find((s) => s.key === key);
  if (existing) {
    existing.items.push(...items);
  } else {
    sections.push({ key, label, items, groups: [] });
  }
}

function buildAsik(raw: unknown, fallbackNik: string): BuiltPatient {
  const record = asRecord(raw);
  const detail = asRecord(record.detail_data);
  const sections: PatientSection[] = [];

  appendSection(
    sections,
    "identitas_pasien",
    "Identitas Pasien",
    flattenRecordSection("asik", detail.data_individu, "Data Individu", (path) =>
      identityMergedKey("asik", path.at(-1) ?? "Field"),
    ),
  );
  appendSection(
    sections,
    "alamat_dan_domisili",
    "Alamat & Domisili",
    flattenRecordSection("asik", detail.data_domisili, "Data Domisili"),
  );

  for (const [arrayKey, sectionKey, sectionLabel] of [
    ["pemeriksaan_mandiri", "asik_pemeriksaan_mandiri", "Pemeriksaan Mandiri"],
    ["pelayanan_nakes", "asik_pelayanan_nakes", "Pelayanan Nakes"],
  ] as const) {
    const items = asArray(record[arrayKey]).flatMap((entry) => {
      const entryRecord = asRecord(entry);
      const layanan =
        typeof entryRecord.layanan === "string" && entryRecord.layanan.trim()
          ? entryRecord.layanan
          : sectionLabel;
      return flattenRecordSection("asik", entryRecord.form_data, layanan);
    });
    appendSection(sections, sectionKey, sectionLabel, items);
  }

  return {
    nik: getNik("asik", raw, fallbackNik),
    source: "asik",
    sections,
    tables: [],
  };
}

export function buildPatientFromRawSource(
  source: RawSource,
  raw: unknown,
  fallbackNik: string,
): BuiltPatient {
  return buildAsik(raw, fallbackNik);
}

export function findIdentity(
  built: BuiltPatient,
  mergedKey: string,
): string | null {
  const id = built.sections.find((s) => s.key === "identitas_pasien");
  if (!id) return null;
  const it = id.items.find(
    (i) => i.merged_key.toLowerCase() === mergedKey.toLowerCase(),
  );
  if (!it) return null;
  const v = it.merged_value;
  if (v === null || v === undefined || v === false) return null;
  const s = String(v);
  return s.trim() ? s : null;
}

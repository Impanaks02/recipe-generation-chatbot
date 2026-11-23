export type HealthResponse = {
  status: string
  application: string
  database: 'connected' | 'unavailable'
  pgvector: 'available' | 'not_installed' | 'unavailable'
  redis: 'connected' | 'unavailable'
}

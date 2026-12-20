# Shared infrastructure only

Permitted: schema validation, canonical serialization, SHA-256, append-only archive writer/reader, generic metrics, logging, and CLI utilities.

Forbidden: sport-specific training data, model weights, feature engineering logic, fitted calibrators, thresholds, or shared prediction state. Add an isolation test whenever a new shared module is introduced.

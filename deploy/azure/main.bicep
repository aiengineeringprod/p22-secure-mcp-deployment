// P22 hardened deployment: Container Apps (external HTTPS ingress for the UI, internal ingress for the API),
// PostgreSQL Flexible Server, Log Analytics, and a user-assigned managed identity.
//
// Status: written from the design, NOT validated with `az bicep build` or deployed. Azure was not reachable
// from the build environment. Fixture mode is the only verified configuration.
//
// Known gap: the PostgreSQL server has public network access disabled, so the API needs a VNet-injected
// Container Apps environment and a private endpoint with private DNS. That network resource set is not in
// this template yet; without it the API cannot reach the database. See deploy/azure/README.md.
targetScope = 'resourceGroup'

@description('Short name used as a prefix for every resource. Lowercase letters and digits, max 12.')
@minLength(3)
@maxLength(12)
param namePrefix string = 'p22mcp'

param location string = resourceGroup().location

@description('Public hostname the UI answers on, for example mcp.contoso.example. Used for Host and Origin allowlists.')
param publicHostname string

@description('OAuth issuer URL that signs access tokens for this resource (for example an Entra ID tenant issuer).')
param jwtIssuer string

@description('Audience this MCP resource accepts. Tokens for other audiences are refused.')
param jwtAudience string = 'p22-ticket-mcp'

@description('Container image for the API (built from backend/Dockerfile and pushed to the registry).')
param apiImage string

@description('Container image for the UI (built from frontend/Dockerfile and pushed to the registry).')
param uiImage string

@secure()
@description('Administrator password for PostgreSQL. Stored as a Container Apps secret. Replace with Entra auth when wired.')
param postgresAdminPassword string

@secure()
@description('JWKS JSON of the identity provider. Public keys only; this is not a secret but is kept out of source.')
param jwksJson string

@secure()
@description('Service credential the MCP server uses toward the ticket system. Never the caller token.')
param downstreamServiceToken string

@minValue(1)
@maxValue(10)
param apiMaxReplicas int = 3

var suffix = uniqueString(resourceGroup().id, namePrefix)
var identityName = '${namePrefix}-id-${suffix}'
var logName = '${namePrefix}-log-${suffix}'
var envName = '${namePrefix}-env-${suffix}'
var pgName = '${namePrefix}-pg-${suffix}'
var apiName = '${namePrefix}-api'
var uiName = '${namePrefix}-ui'

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logName
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: envName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource postgres 'Microsoft.DBforPostgreSQL/flexibleServers@2023-12-01-preview' = {
  name: pgName
  location: location
  sku: {
    name: 'Standard_B1ms'
    tier: 'Burstable'
  }
  properties: {
    version: '16'
    administratorLogin: 'p22admin'
    administratorLoginPassword: postgresAdminPassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    network: { publicNetworkAccess: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
  }
}

resource database 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2023-12-01-preview' = {
  parent: postgres
  name: 'p22'
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
}

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: apiName
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      // The API is reachable only from the UI app inside the environment.
      ingress: {
        external: false
        targetPort: 8000
        transport: 'http'
        allowInsecure: false
      }
      secrets: [
        { name: 'database-url', value: 'postgresql+asyncpg://p22admin:${postgresAdminPassword}@${postgres.properties.fullyQualifiedDomainName}:5432/p22?ssl=require' }
        { name: 'jwks-json', value: jwksJson }
        { name: 'downstream-token', value: downstreamServiceToken }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'FIXTURE_ISSUER', value: 'false' }
            { name: 'JWT_JWKS_JSON', secretRef: 'jwks-json' }
            { name: 'JWT_ISSUER', value: jwtIssuer }
            { name: 'JWT_AUDIENCE', value: jwtAudience }
            { name: 'REQUIRE_HTTPS', value: 'true' }
            { name: 'TRUST_FORWARDED_PROTO', value: 'true' }
            // The UI proxies to the API with the internal app name as Host, so both names are allowed.
            { name: 'ALLOWED_HOSTS', value: '${publicHostname},${apiName}' }
            { name: 'ALLOWED_ORIGINS', value: 'https://${publicHostname}' }
            { name: 'RATE_LIMIT_PER_MINUTE', value: '120' }
            { name: 'DOWNSTREAM_SERVICE_TOKEN', secretRef: 'downstream-token' }
            { name: 'DOWNSTREAM_DEADLINE_MS', value: '500' }
          ]
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: apiMaxReplicas
      }
    }
  }
}

resource ui 'Microsoft.App/containerApps@2024-03-01' = {
  name: uiName
  location: location
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      ingress: {
        external: true
        targetPort: 8080
        transport: 'http'
        allowInsecure: false
        customDomains: []
      }
    }
    template: {
      containers: [
        {
          name: 'ui'
          image: uiImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'BACKEND_UPSTREAM', value: 'http://${apiName}' }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

output uiFqdn string = ui.properties.configuration.ingress.fqdn
output apiInternalFqdn string = api.properties.configuration.ingress.fqdn
output postgresServer string = postgres.properties.fullyQualifiedDomainName

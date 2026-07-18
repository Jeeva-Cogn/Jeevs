{{- define "jeevs.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "jeevs.fullname" -}}
{{- printf "%s-%s" .Release.Name (include "jeevs.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "jeevs.labels" -}}
app.kubernetes.io/name: {{ include "jeevs.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: control-plane
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}

{{- define "jeevs.selectorLabels" -}}
app.kubernetes.io/name: {{ include "jeevs.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

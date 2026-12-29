variable "name_prefix" {
  type = string
}

variable "environment" {
  type = string
}

variable "latency_p95_hard_cap_ms" {
  type    = number
  default = 4000
}

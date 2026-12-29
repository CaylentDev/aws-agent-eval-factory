variable "name_prefix" {
  type = string
}

variable "environment" {
  type = string
}

variable "schedule_expression" {
  type    = string
  default = "rate(1 day)"
}

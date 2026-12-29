resource "aws_budgets_budget" "agent_eval_spend" {
  name         = "${var.name_prefix}-${var.environment}-eval-budget"
  budget_type  = "COST"
  limit_amount = var.monthly_limit_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
}

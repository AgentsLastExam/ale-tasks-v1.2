variable "cluster_name" {
  description = "Name of the Minikube cluster"
  type        = string
  default     = "webapp-cluster"
}

variable "cpus" {
  description = "Number of CPUs allocated to the Minikube cluster"
  type        = number
  default     = 4
}

variable "memory" {
  description = "Amount of memory in MB allocated to the Minikube cluster"
  type        = number
  default     = 8192
}

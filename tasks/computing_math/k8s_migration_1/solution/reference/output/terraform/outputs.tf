output "cluster_endpoint" {
  description = "The Kubernetes API server endpoint for the Minikube cluster"
  value       = minikube_cluster.webapp.host
}

output "cluster_name" {
  description = "Name of the Minikube cluster"
  value       = minikube_cluster.webapp.cluster_name
}

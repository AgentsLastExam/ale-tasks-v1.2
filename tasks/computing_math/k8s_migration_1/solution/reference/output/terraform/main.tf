resource "minikube_cluster" "webapp" {
  cluster_name       = var.cluster_name
  driver             = "docker"
  cpus               = var.cpus
  memory             = var.memory
  kubernetes_version = "v1.29.0"
  cni                = "calico"

  addons = [
    "ingress",
    "metrics-server",
    "storage-provisioner",
    "dashboard",
  ]
}

resource "helm_release" "webapp" {
  name       = "webapp"
  chart      = "../helm/webapp-chart"
  namespace  = "default"

  depends_on = [minikube_cluster.webapp]
}

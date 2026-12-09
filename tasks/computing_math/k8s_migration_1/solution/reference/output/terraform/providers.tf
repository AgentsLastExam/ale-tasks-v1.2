terraform {
  required_version = ">= 1.7.0"

  required_providers {
    minikube = {
      source  = "scott-the-programmer/minikube"
      version = "~> 0.3"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.25"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.12"
    }
  }
}

provider "kubernetes" {
  host                   = minikube_cluster.webapp.host
  client_certificate     = minikube_cluster.webapp.client_certificate
  client_key             = minikube_cluster.webapp.client_key
  cluster_ca_certificate = minikube_cluster.webapp.cluster_ca_certificate
}

provider "helm" {
  kubernetes {
    host                   = minikube_cluster.webapp.host
    client_certificate     = minikube_cluster.webapp.client_certificate
    client_key             = minikube_cluster.webapp.client_key
    cluster_ca_certificate = minikube_cluster.webapp.cluster_ca_certificate
  }
}

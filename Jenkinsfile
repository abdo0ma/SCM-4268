pipeline {
    agent any
    options {
        disableConcurrentBuilds()
        timeout(time: 35, unit: 'MINUTES')
    }
    stages {
        stage('Verify checkout') {
            steps {
                sh 'git log -1 --oneline'
            }
        }
        stage('Test, build and deploy to kind') {
            steps {
                sh 'bash pipeline.sh'
            }
        }
    }
    post {
        always {
            archiveArtifacts artifacts: 'evidence/pipeline.log', allowEmptyArchive: true
            echo "Jenkins run: ${env.BUILD_URL}"
        }
    }
}

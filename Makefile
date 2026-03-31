.PHONY: swarm-cluster

swarm-cluster:
	ansible-playbook -i hosts playbook.yml --ask-become-pass -e @extra-vars.yml

build:
	docker build -t princess-kingdom:latest .

deploy:
	docker stack deploy \
		--with-registry-auth \
		-c docker-compose.yml \
		-c docker-compose-override.stack.yml \
		kingdom
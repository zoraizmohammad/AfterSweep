FROM nginxinc/nginx-unprivileged:1.30.3-alpine

COPY default.conf /etc/nginx/conf.d/default.conf
COPY public/ /srv/aftersweep/
USER 101

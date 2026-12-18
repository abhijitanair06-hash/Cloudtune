FROM nginx:stable-alpine

COPY nginx.conf /etc/nginx/nginx.conf
COPY --chown=nginx:nginx index.html style.css manifest.json service-worker.js /usr/share/nginx/html/
COPY --chown=nginx:nginx icons/ /usr/share/nginx/html/icons/
COPY --chown=nginx:nginx app.js device-sync.js device-management.js session-management.js recommendations.js statistics.js yearly-recap.js smart-playlists.js listener.js karaoke.js thought-search.js visualizer.js pwa.js /usr/share/nginx/html/

USER nginx

EXPOSE 8080

STOPSIGNAL SIGQUIT

ENTRYPOINT ["nginx"]
CMD ["-g", "daemon off;"]

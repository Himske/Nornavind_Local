const browseButton = document.getElementById("browse-folders");
const folderInput = document.getElementById("media-folder");
const folderToken = document.getElementById("media-folder-token");
const csrfToken = document.querySelector('input[name="csrf_token"]');
const folderStatus = document.getElementById("folder-status");

browseButton.addEventListener("click", async () => {
    browseButton.disabled = true;
    folderStatus.textContent = "Choose a folder in the Windows dialog.";
    try {
        const response = await fetch("/media-folders", {
            method: "POST",
            headers: { "X-CSRF-Token": csrfToken.value },
        });
        const data = await response.json();
        if (!response.ok) {
            folderStatus.textContent = typeof data.detail === "string" ? data.detail : "Unable to open the folder picker.";
        } else if (data === null) {
            folderStatus.textContent = "No folder selected.";
        } else {
            folderInput.value = data.path;
            folderToken.value = data.token;
            folderStatus.textContent = "";
            folderInput.focus();
        }
    } catch (error) {
        folderStatus.textContent = "Unable to open the folder picker. Check your connection and try again.";
    } finally {
        browseButton.disabled = false;
    }
});
